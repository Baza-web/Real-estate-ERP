"""Phase 8b: Contract Cancellation -- docs/BUILD_PROMPT.md 4.4.6: "Cancellation:
forfeiture calc -> approval -> credit note / refund Payment Entry -> reverse
recognised revenue -> unit back to Available."

Submitting a Contract Cancellation *is* the approval step (same pattern this
app already uses for Sale Contract/Revenue Run/Progress Claim rather than a
separate Workflow doctype): compute() runs on every save while still a draft
so staff can see the forfeiture math before approving it, process() runs
once on submit and does the whole sequence in one request -- post whatever
GL postings are needed, then cancel the underlying Sale Contract, which
already knows how to release the unit back to Available and void any
Pending/Approved Commission Entry (services/sale_contract.py's own
on_cancel()). This module adds nothing to that part -- it only adds what
Sale Contract cancellation doesn't already do: the forfeiture/refund split
and reversing whatever revenue this specific contract had already
recognised.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate

from prime_estate.services.invoicing import (
	_get_company_for_contract,
	_get_or_create_contract_liability_account,
)
from prime_estate.services.revenue_run import (
	_construction_wip_account,
	_contract_asset_account,
	_cost_of_sales_account,
	_get_or_create_company_account,
	_revenue_account,
)

#: Mirrors services.unit_status.TRANSITIONS -- Registered/Handed Over have no
#: path back to Available, so cancelling a Sale Contract once the unit is
#: that far along isn't "release the unit and refund the deposit", it's
#: unwinding a completed conveyance. Out of scope for this doctype.
NOT_CANCELLABLE_STATUSES = {"Registered", "Handed Over"}

DEFAULT_FORFEITURE_PERCENTAGE = 10


def compute(doc) -> None:
	"""Called from Contract Cancellation.validate() on every save, draft or
	not -- always recomputed from the Sale Contract's own current state,
	never trusted from a prior save."""
	contract = frappe.get_doc("Sale Contract", doc.sale_contract)
	if contract.docstatus != 1:
		frappe.throw(_("Sale Contract {0} is not a submitted contract.").format(doc.sale_contract))

	unit_status_now = frappe.db.get_value("Property Unit", contract.unit, "status")
	if unit_status_now in NOT_CANCELLABLE_STATUSES:
		frappe.throw(
			_(
				"Unit {0} is already {1} -- services.unit_status.TRANSITIONS has no path back to"
				" Available from there, so this isn't a cancellation anymore."
			).format(contract.unit, unit_status_now)
		)

	if doc.forfeiture_percentage is None or doc.forfeiture_percentage == "":
		company = _get_company_for_contract(contract)
		doc.forfeiture_percentage = (
			frappe.db.get_value("Company", company, "default_forfeiture_percentage") or DEFAULT_FORFEITURE_PERCENTAGE
		)

	paid = sum(flt(row.paid_amount) for row in contract.schedule)
	doc.paid_to_date = paid
	doc.forfeited_amount = paid * flt(doc.forfeiture_percentage) / 100
	doc.refundable_amount = paid - doc.forfeited_amount


def _forfeited_income_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "forfeited_income_account", "Forfeited Deposit Income", "Direct Income", "Income Account"
	)


def _post_cancellation_journal_entry(doc, contract, company: str) -> str | None:
	"""Clears the Contract Liability balance this contract built up -- the
	forfeited portion becomes income outright, the rest goes back out the
	door as cash. Skipped entirely when nothing was ever paid (a cancelled
	Held/Reserved/Booked contract with no invoices yet is the common case,
	and there's nothing to reverse financially for it)."""
	if not flt(doc.paid_to_date):
		return None

	liability_account = _get_or_create_contract_liability_account(company)

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = doc.cancellation_date
	je.user_remark = _("Contract Cancellation {0} -- Sale Contract {1}, unit {2}.").format(
		doc.name, doc.sale_contract, contract.unit
	)
	je.append(
		"accounts",
		{"account": liability_account, "debit_in_account_currency": flt(doc.paid_to_date), "property_unit": contract.unit},
	)
	if flt(doc.forfeited_amount):
		je.append(
			"accounts",
			{
				"account": _forfeited_income_account(company),
				"credit_in_account_currency": flt(doc.forfeited_amount),
				"property_unit": contract.unit,
			},
		)
	if flt(doc.refundable_amount):
		from erpnext.accounts.doctype.journal_entry.journal_entry import get_default_bank_cash_account

		bank_cash = get_default_bank_cash_account(company, "Bank", fetch_balance=False) or get_default_bank_cash_account(
			company, "Cash", fetch_balance=False
		)
		if not bank_cash:
			frappe.throw(_("Company {0} has no default Bank/Cash account configured.").format(company))
		je.append(
			"accounts",
			{
				"account": bank_cash.account,
				"credit_in_account_currency": flt(doc.refundable_amount),
				"property_unit": contract.unit,
			},
		)

	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


def _post_revenue_reversal_journal_entry(doc, contract, company: str) -> str | None:
	"""Reverses exactly this one contract's cumulative_revenue_recognized/
	cumulative_cost_of_sales_recognized -- never the Revenue Run doc itself
	(which would also touch every other contract that run covered). The
	liability/asset split mirrors revenue_run.post()'s own math, just with
	this contract's full recognised-to-date balance standing in for one
	run's delta."""
	revenue_contract_name = contract.revenue_contract
	if not revenue_contract_name or not frappe.db.exists("Revenue Contract", revenue_contract_name):
		return None

	revenue_contract = frappe.get_doc("Revenue Contract", revenue_contract_name)
	recognised_revenue = flt(revenue_contract.cumulative_revenue_recognized)
	recognised_cost = flt(revenue_contract.cumulative_cost_of_sales_recognized)
	if not recognised_revenue and not recognised_cost:
		return None

	from prime_estate.services.revenue_run import invoiced_to_date

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = doc.cancellation_date
	je.user_remark = _("Revenue reversal for Contract Cancellation {0} -- Sale Contract {1}.").format(
		doc.name, doc.sale_contract
	)

	if recognised_revenue:
		invoiced = invoiced_to_date(contract.name, getdate(doc.cancellation_date))
		liability_portion = max(min(recognised_revenue, invoiced), 0.0)
		asset_portion = recognised_revenue - liability_portion

		je.append(
			"accounts",
			{"account": _revenue_account(company), "debit_in_account_currency": recognised_revenue, "property_unit": contract.unit},
		)
		if liability_portion:
			je.append(
				"accounts",
				{
					"account": _get_or_create_contract_liability_account(company),
					"credit_in_account_currency": liability_portion,
					"property_unit": contract.unit,
				},
			)
		if asset_portion:
			je.append(
				"accounts",
				{"account": _contract_asset_account(company), "credit_in_account_currency": asset_portion, "property_unit": contract.unit},
			)

	if recognised_cost:
		je.append(
			"accounts",
			{"account": _construction_wip_account(company), "debit_in_account_currency": recognised_cost, "property_unit": contract.unit},
		)
		je.append(
			"accounts",
			{"account": _cost_of_sales_account(company), "credit_in_account_currency": recognised_cost, "property_unit": contract.unit},
		)

	je.insert(ignore_permissions=True)
	je.submit()

	revenue_contract.db_set("cumulative_revenue_recognized", 0)
	revenue_contract.db_set("cumulative_cost_of_sales_recognized", 0)
	return je.name


def process(doc) -> None:
	"""Called from Contract Cancellation.on_submit() -- submitting this doc
	*is* the approval step."""
	contract = frappe.get_doc("Sale Contract", doc.sale_contract)
	company = _get_company_for_contract(contract)

	doc.db_set("cancellation_journal_entry", _post_cancellation_journal_entry(doc, contract, company))
	doc.db_set("revenue_reversal_journal_entry", _post_revenue_reversal_journal_entry(doc, contract, company))

	contract.cancel()
