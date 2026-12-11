"""Phase 6a: construction cost control -- a Bill of Quantities (budget) and
Progress Claims (actual spend, via Purchase Invoice) per Building/Cost Code,
replacing the hand-posted Journal Entry docs/PHASE5_PLAN.md used to stand in
for real cost data. A Progress Claim's Purchase Invoice carries the Building
*and* Cost Code Accounting Dimensions on an Account.is_construction_cost-
flagged expense account -- exactly the GL shape services.revenue.py's
cost_incurred_to_date() already reads, so Phase 5's code needs no changes at
all; this phase just means those entries now arrive from a real claim instead
of by hand.

Scope, stated explicitly: docs/BUILD_PROMPT.md 4.7's full procurement/stores
table (Material Request, RFQ, Purchase Order, Stock Entry, warehouse-per-site)
is NOT built here. A Progress Claim posts straight to a Purchase Invoice --
there is no separate "open subcontract PO" commitment stage in this build, so
there is nothing distinct for a Commitment Register to show as "Committed"
(nothing is committed-but-not-yet-actual when every claim becomes GL-actual
in the same step). The Commitment Register report therefore shows Original
Budget / Revisions / Current Budget / Actual / Variance only -- approximate
but honest, same discipline as every other stated simplification in this app.

Retention and advance recovery are modelled as a plain Journal Entry moving
the amount out of the contractor's own payable balance into Retention
Payable / an advance account, rather than ERPNext's Purchase Invoice
deduction-tax mechanics -- same "a small, well-tested function" preference as
the rest of this app, and the same explicit-JE-construction style Revenue Run
already uses.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today


def _latest(doctype: str, as_of, filters: dict | None = None) -> str | None:
	as_of = getdate(as_of or today())
	filters = dict(filters or {})
	filters["effective_from"] = ["<=", as_of]
	rows = frappe.get_all(doctype, filters=filters, fields=["name"], order_by="effective_from desc", limit=1)
	return rows[0].name if rows else None


def get_boq(building: str, as_of=None):
	"""The Bill of Quantities active for `building` on `as_of` (default:
	today), or None if no BOQ has an effective_from on or before that date --
	never a guessed budget."""
	name = _latest("Bill of Quantities", as_of, filters={"building": building})
	return frappe.get_doc("Bill of Quantities", name) if name else None


def boq_amount_for_cost_code(building: str, cost_code: str, as_of=None) -> float:
	boq = get_boq(building, as_of)
	if not boq:
		return 0.0
	return flt(sum(flt(item.amount) for item in boq.items if item.cost_code == cost_code))


def variation_total_for_cost_code(building: str, cost_code: str, as_of=None) -> float:
	as_of = getdate(as_of or today())
	rows = frappe.get_all(
		"Variation Order",
		filters={"building": building, "cost_code": cost_code, "effective_from": ["<=", as_of]},
		pluck="revised_amount",
	)
	return flt(sum(flt(r) for r in rows))


def current_budget(building: str, cost_code: str, as_of=None) -> float:
	"""The BOQ amount for this cost code plus every Variation Order on/before
	`as_of` -- a Variation Order is always a new row, never an edit to a
	prior BOQ Item."""
	return boq_amount_for_cost_code(building, cost_code, as_of) + variation_total_for_cost_code(
		building, cost_code, as_of
	)


def actual_for_cost_code(building: str, cost_code: str, as_of=None) -> float:
	"""GL spend for this cost code specifically, on an is_construction_cost
	account -- the same query services.revenue.cost_incurred_to_date() runs
	for a whole building, narrowed by the Cost Code Accounting Dimension
	(patches/v1_0/create_cost_code_accounting_dimension.py)."""
	as_of = getdate(as_of or today())
	accounts = frappe.get_all("Account", filters={"is_construction_cost": 1}, pluck="name")
	if not accounts:
		return 0.0

	net = frappe.db.sql(
		"""
		select sum(debit) - sum(credit)
		from `tabGL Entry`
		where building = %(building)s
		  and cost_code = %(cost_code)s
		  and account in %(accounts)s
		  and posting_date <= %(as_of)s
		  and is_cancelled = 0
		""",
		{"building": building, "cost_code": cost_code, "accounts": accounts, "as_of": as_of},
	)[0][0]
	return flt(net)


def _get_company_for_building(building: str) -> str:
	project = frappe.db.get_value("Building", building, "project")
	company = project and frappe.db.get_value("Development Project", project, "company")
	if not company:
		frappe.throw(_("Building {0}'s project has no Company set -- cannot raise a Purchase Invoice.").format(building))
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


def _retention_payable_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "retention_payable_account", "Retention Payable", "Current Liabilities", "Current Liability"
	)


def _contractor_advance_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "contractor_advance_account", "Advance to Contractors", "Current Assets", "Current Asset"
	)


def post_progress_claim(doc) -> None:
	"""On submit: raise a Purchase Invoice for the full certified_value
	against construction_expense_account (tagged with this claim's Building
	and Cost Code dimensions), then -- only if there's retention or an
	advance to recover -- a Journal Entry moving that amount out of the
	contractor's payable into Retention Payable / the advance account, so
	what's actually still owed equals net_payable."""
	company = _get_company_for_building(doc.building)

	invoice = frappe.new_doc("Purchase Invoice")
	invoice.supplier = doc.contractor
	invoice.company = company
	invoice.currency = frappe.db.get_value("Company", company, "default_currency")
	invoice.posting_date = doc.period_end_date
	invoice.bill_no = doc.name
	invoice.bill_date = doc.period_end_date
	invoice.append(
		"items",
		{
			"item_code": _get_or_create_progress_claim_item(),
			"item_name": _("Progress Claim {0}").format(doc.name),
			"description": _("Certified work -- {0}, cost code {1}, building {2}").format(
				doc.name, doc.cost_code, doc.building
			),
			"qty": 1,
			"rate": flt(doc.certified_value),
			"expense_account": doc.construction_expense_account,
			"cost_center": frappe.db.get_value("Company", company, "cost_center"),
			"building": doc.building,
			"cost_code": doc.cost_code,
		},
	)
	invoice.insert(ignore_permissions=True)
	invoice.submit()
	doc.db_set("purchase_invoice", invoice.name)

	withheld = flt(doc.retention_held) + flt(doc.advance_recovery)
	if withheld:
		je = _post_retention_advance_journal_entry(company, doc, invoice)
		doc.db_set("retention_journal_entry", je)


def _get_or_create_progress_claim_item() -> str:
	"""Get-or-create the one generic, non-stock service Item every Progress
	Claim's Purchase Invoice line is billed against -- same idempotent shape
	as services.invoicing._get_or_create_instalment_item()."""
	item_code = "CONSTRUCTION-PROGRESS-CLAIM"
	if frappe.db.exists("Item", item_code):
		return item_code

	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": item_code,
			"item_name": "Construction Progress Claim",
			"item_group": "Services",
			"stock_uom": "Nos",
			"is_stock_item": 0,
			"include_item_in_manufacturing": 0,
		}
	).insert(ignore_permissions=True)
	return item_code


def _post_retention_advance_journal_entry(company: str, doc, invoice) -> str:
	payable_account = invoice.credit_to

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = doc.period_end_date
	je.user_remark = _("Retention/advance withheld against Progress Claim {0}.").format(doc.name)

	je.append(
		"accounts",
		{
			"account": payable_account,
			"party_type": "Supplier",
			"party": doc.contractor,
			"debit_in_account_currency": flt(doc.retention_held) + flt(doc.advance_recovery),
			"building": doc.building,
			"cost_code": doc.cost_code,
		},
	)
	if flt(doc.retention_held):
		je.append(
			"accounts",
			{
				"account": _retention_payable_account(company),
				"credit_in_account_currency": flt(doc.retention_held),
				"building": doc.building,
				"cost_code": doc.cost_code,
			},
		)
	if flt(doc.advance_recovery):
		je.append(
			"accounts",
			{
				"account": _contractor_advance_account(company),
				"credit_in_account_currency": flt(doc.advance_recovery),
				"building": doc.building,
				"cost_code": doc.cost_code,
			},
		)

	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


def unpost_progress_claim(doc) -> None:
	"""On cancel: cancel the retention/advance Journal Entry (if any) and the
	Purchase Invoice -- reversed, not deleted, same discipline as Revenue
	Run's unpost()."""
	if doc.retention_journal_entry:
		_cancel_doc("Journal Entry", doc.retention_journal_entry)
	if doc.purchase_invoice:
		_cancel_doc("Purchase Invoice", doc.purchase_invoice)


def _cancel_doc(doctype: str, name: str) -> None:
	entry = frappe.get_doc(doctype, name)
	if entry.docstatus == 1:
		entry.cancel()


def released_retention_to_date(progress_claim: str, exclude: str | None = None) -> float:
	filters = {"progress_claim": progress_claim, "docstatus": 1}
	if exclude:
		filters["name"] = ["!=", exclude]
	rows = frappe.get_all("Retention Release", filters=filters, pluck="release_amount")
	return flt(sum(flt(r) for r in rows))


def validate_retention_release(doc) -> None:
	claim = frappe.get_doc("Progress Claim", doc.progress_claim)
	if claim.docstatus != 1:
		frappe.throw(_("Progress Claim {0} must be submitted before its retention can be released.").format(claim.name))

	already_released = released_retention_to_date(doc.progress_claim, exclude=doc.name)
	remaining = flt(claim.retention_held) - already_released
	if flt(doc.release_amount) > remaining:
		frappe.throw(
			_("Release Amount {0} exceeds the {1} retention still held against Progress Claim {2}.").format(
				doc.release_amount, remaining, claim.name
			)
		)


def post_retention_release(doc) -> None:
	claim = frappe.get_doc("Progress Claim", doc.progress_claim)
	company = _get_company_for_building(claim.building)
	payable_account = frappe.db.get_value("Purchase Invoice", claim.purchase_invoice, "credit_to")

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = doc.release_date
	je.user_remark = _("Retention released against Progress Claim {0}.").format(claim.name)
	je.append(
		"accounts",
		{
			"account": _retention_payable_account(company),
			"debit_in_account_currency": flt(doc.release_amount),
			"building": claim.building,
			"cost_code": claim.cost_code,
		},
	)
	je.append(
		"accounts",
		{
			"account": payable_account,
			"party_type": "Supplier",
			"party": claim.contractor,
			"credit_in_account_currency": flt(doc.release_amount),
			"building": claim.building,
			"cost_code": claim.cost_code,
		},
	)
	je.insert(ignore_permissions=True)
	je.submit()
	doc.db_set("journal_entry", je.name)


def unpost_retention_release(doc) -> None:
	if doc.journal_entry:
		_cancel_doc("Journal Entry", doc.journal_entry)
