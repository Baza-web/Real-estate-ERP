"""Phase 6b: channel partner commission ledger -- one Commission Entry per
Sale Contract whose originating Unit Booking names a Channel Partner.

The partner's commission terms (type/rate/amount) are snapshotted onto the
Commission Entry at the moment the contract is submitted -- never re-read
live off Channel Partner afterward, so a later change to a partner's rate
never alters a commission already earned. Status (Pending -> Approved ->
Paid, or -> Void) only changes through the functions below, via
`doc.db_set()` -- never a plain `doc.save()` with an edited status field --
same discipline as services.unit_status and services.construction;
Commission Entry.validate() throws on any other path.

mark_paid() posts a Journal Entry (Debit Commission Expense, Credit
Commission Payable) -- same explicit-JE-construction style
services.construction and services.revenue_run already use, in preference
to a heavier built-in mechanism we can't verify without live testing.
"""

import frappe
from frappe import _
from frappe.utils import flt, today


def _get_company_for_unit(unit: str) -> str:
	"""Same shape as services.invoicing._get_company_for_contract(), keyed
	off a unit directly rather than a whole contract doc."""
	project = frappe.db.get_value("Property Unit", unit, "project")
	company = project and frappe.db.get_value("Development Project", project, "company")
	if not company:
		frappe.throw(_("Unit {0}'s project has no Company set -- cannot raise a commission posting.").format(unit))
	return company


def _get_or_create_company_account(
	company: str, field_name: str, account_name: str, parent_group_name: str, account_type: str
) -> str:
	"""Same lazy get-or-create shape as
	services.invoicing._get_or_create_contract_liability_account()."""
	existing = frappe.db.get_value("Company", company, field_name)
	if existing and frappe.db.exists("Account", existing):
		return existing

	abbr = frappe.db.get_value("Company", company, "abbr")
	full_name = f"{account_name} - {abbr}"
	if not frappe.db.exists("Account", full_name):
		parent = frappe.db.get_value("Account", {"company": company, "account_name": parent_group_name, "is_group": 1})
		if not parent:
			frappe.throw(
				_("Company {0} has no {1} account to create {2} under -- set up its Chart of Accounts first.").format(
					company, parent_group_name, account_name
				)
			)
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": account_name,
				"company": company,
				"parent_account": parent,
				"is_group": 0,
				"account_type": account_type,
				"account_currency": frappe.db.get_value("Company", company, "default_currency"),
			}
		).insert(ignore_permissions=True)

	frappe.db.set_value("Company", company, field_name, full_name)
	return full_name


def _commission_expense_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "commission_expense_account", "Channel Partner Commission", "Expenses", "Expense Account"
	)


def _commission_payable_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "commission_payable_account", "Commission Payable", "Current Liabilities", "Current Liability"
	)


def create_commission_entry(contract) -> str | None:
	"""Called from services.sale_contract.on_submit(). Looks at the Unit
	Booking this contract came from (contract.unit_booking) for a
	channel_partner; returns None (no-op) if there isn't one or the contract
	has no Unit Booking at all -- not every sale goes through a partner."""
	if not contract.unit_booking:
		return None

	channel_partner = frappe.db.get_value("Unit Booking", contract.unit_booking, "channel_partner")
	if not channel_partner:
		return None

	partner = frappe.get_doc("Channel Partner", channel_partner)
	basis_amount = flt(contract.agreed_price)
	commission_amount = (
		flt(basis_amount) * flt(partner.commission_rate) / 100
		if partner.commission_type == "Percentage"
		else flt(partner.commission_amount)
	)

	entry = frappe.get_doc(
		{
			"doctype": "Commission Entry",
			"sale_contract": contract.name,
			"channel_partner": channel_partner,
			"basis_amount": basis_amount,
			"commission_type": partner.commission_type,
			"commission_rate": partner.commission_rate,
			"commission_amount": commission_amount,
		}
	)
	entry.insert(ignore_permissions=True)
	return entry.name


def void_for_contract(sale_contract: str) -> None:
	"""Called from services.sale_contract.on_cancel(). Voids any Pending or
	Approved Commission Entry for this contract -- never one already Paid,
	same discipline CLAUDE.md documents for Unit Booking on Sale Contract
	cancellation: a historical, already-settled record is never silently
	undone."""
	rows = frappe.get_all(
		"Commission Entry",
		filters={"sale_contract": sale_contract, "status": ["in", ["Pending", "Approved"]]},
		pluck="name",
	)
	for name in rows:
		frappe.get_doc("Commission Entry", name).db_set("status", "Void", update_modified=True)


@frappe.whitelist()
def approve(commission_entry: str) -> None:
	entry = frappe.get_doc("Commission Entry", commission_entry)
	if entry.status != "Pending":
		frappe.throw(_("Commission Entry {0} must be Pending to approve -- it is {1}.").format(entry.name, entry.status))
	entry.db_set("status", "Approved", update_modified=True)
	entry.db_set("approved_on", today(), update_modified=True)


@frappe.whitelist()
def mark_paid(commission_entry: str) -> str:
	"""Posts Debit Commission Expense / Credit Commission Payable for the
	commission_amount, then marks the entry Paid. Requires the entry to
	already be Approved -- a commission is never paid straight from
	Pending."""
	entry = frappe.get_doc("Commission Entry", commission_entry)
	if entry.status != "Approved":
		frappe.throw(_("Commission Entry {0} must be Approved before it can be marked Paid -- it is {1}.").format(
			entry.name, entry.status
		))

	company = _get_company_for_unit(entry.unit)

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = today()
	je.user_remark = _("Channel partner commission paid -- {0}, Sale Contract {1}.").format(
		entry.channel_partner, entry.sale_contract
	)
	je.append(
		"accounts",
		{
			"account": _commission_expense_account(company),
			"debit_in_account_currency": flt(entry.commission_amount),
		},
	)
	je.append(
		"accounts",
		{
			"account": _commission_payable_account(company),
			"credit_in_account_currency": flt(entry.commission_amount),
		},
	)
	je.insert(ignore_permissions=True)
	je.submit()

	entry.db_set("journal_entry", je.name, update_modified=True)
	entry.db_set("status", "Paid", update_modified=True)
	entry.db_set("paid_on", today(), update_modified=True)
	return je.name
