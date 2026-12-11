"""Phase 5d: the Revenue Run engine -- IFRS 15 / SLFRS 15 percentage-of-
completion revenue recognition, run per Building per period.

compute() (called on every save of a draft Revenue Run, via the controller's
validate(), and again right before submit so a late cost-estimate revision or
a newly-raised invoice is picked up) fills the run's child table and header
progress fields from every non-cancelled Revenue Contract on that building --
it never deletes or restates a contract's history, only ever adds the delta
from its own last submitted run. post() (on_submit) turns those deltas into
two Journal Entries -- one for the revenue leg, one for cost of sales -- each
line carrying the Property Unit Accounting Dimension (docs/BUILD_PROMPT.md
4.6: "creates Journal Entries with Property Unit dimension"), and pushes the
new cumulative balances onto each Revenue Contract. unpost() (on_cancel)
reverses both Journal Entries and rolls those balances back.

Over Time contracts recognise percent_complete x transaction_price (revenue)
and percent_complete x estimated_unit_cost (cost of sales) each run, always
posting only the delta from the contract's own opening balance. Point in Time
contracts recognise nothing until the run whose period covers the unit's
"Handed Over" status transition (read from Unit Status Log, the same append-
only log services.unit_status.transition() already writes), then recognise
the full remaining balance in that one run; a re-run after that is a safe
no-op since the opening balance already equals the full amount.

Revenue Contract's own `reference_type` options on Journal Entry Account
don't include this doctype, so traceability from a JE line back to its
contract is by the Property Unit dimension + the posting Revenue Run, not a
reference field.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate

from prime_estate.services import revenue
from prime_estate.services.invoicing import (
	_get_company_for_contract,
	_get_or_create_contract_liability_account,
)


@frappe.whitelist()
def generate(building: str, period_end_date) -> str:
	"""Create and insert a new draft Revenue Run for `building` as of
	`period_end_date` -- its own validate() (below) fills the lines."""
	doc = frappe.new_doc("Revenue Run")
	doc.building = building
	doc.period_end_date = period_end_date
	doc.insert()
	return doc.name


def compute(doc) -> None:
	"""Fill doc's header progress fields and `lines` child table. Safe to
	call more than once on the same draft (e.g. re-saving after a cost
	estimate revision) -- it always rebuilds from current Revenue Contract
	state, never from its own previous output."""
	as_of = getdate(doc.period_end_date)

	estimate = revenue.get_cost_estimate(doc.building, as_of)
	if not estimate:
		frappe.throw(
			_("Building {0} has no Project Cost Estimate effective on or before {1}.").format(
				doc.building, doc.period_end_date
			)
		)

	doc.total_estimated_cost = estimate.total_estimated_cost
	doc.cost_incurred_to_date = revenue.cost_incurred_to_date(doc.building, as_of)
	percent = revenue.percent_complete(doc.building, as_of) or 0.0
	doc.percent_complete = percent * 100

	unit_costs = _allocate_unit_costs(doc.building, estimate.total_estimated_cost)

	doc.lines = []
	for row in frappe.get_all(
		"Revenue Contract", filters={"building": doc.building, "status": ["!=", "Cancelled"]}, fields=["name"]
	):
		contract = frappe.get_doc("Revenue Contract", row.name)
		_append_line(doc, contract, percent, unit_costs.get(contract.unit, 0.0), as_of)


def _allocate_unit_costs(building: str, total_estimated_cost) -> dict:
	"""This building's total estimated cost, spread across every non-
	cancelled Revenue Contract's unit in proportion to that contract's
	transaction_price -- a relative-value allocation, not a floor-area one,
	since transaction price already reflects each unit's relative worth."""
	contracts = frappe.get_all(
		"Revenue Contract", filters={"building": building, "status": ["!=", "Cancelled"]}, fields=["unit", "transaction_price"]
	)
	total_price = sum(flt(c.transaction_price) for c in contracts)
	if not total_price:
		return {}
	return {c.unit: flt(total_estimated_cost) * flt(c.transaction_price) / total_price for c in contracts}


def invoiced_to_date(sale_contract: str, as_of) -> float:
	"""Sum of grand_total across this Sale Contract's submitted Sales
	Invoices on or before `as_of` -- also used by the 5e reports (Contract
	Asset/Liability, Revenue Reconciliation), not just this engine."""
	rows = frappe.get_all(
		"Sales Invoice",
		filters={"sale_contract": sale_contract, "docstatus": 1, "posting_date": ["<=", as_of]},
		pluck="grand_total",
	)
	return flt(sum(flt(r) for r in rows))


def _handover_date(unit: str):
	"""The date Property Unit `unit` first transitioned to "Handed Over"
	(services.unit_status.transition()'s own log), or None if it never has."""
	creation = frappe.db.get_value(
		"Unit Status Log", {"unit": unit, "new_status": "Handed Over"}, "creation", order_by="creation asc"
	)
	return getdate(creation) if creation else None


def _append_line(doc, contract, building_percent_complete: float, estimated_unit_cost: float, as_of) -> None:
	opening_revenue = flt(contract.cumulative_revenue_recognized)
	opening_cost = flt(contract.cumulative_cost_of_sales_recognized)

	if contract.revenue_recognition_method == "Over Time":
		closing_revenue = flt(contract.transaction_price) * building_percent_complete
		closing_cost = flt(estimated_unit_cost) * building_percent_complete
	elif contract.revenue_recognition_method == "Point in Time":
		handover_date = _handover_date(contract.unit)
		handed_over = handover_date is not None and handover_date <= as_of
		closing_revenue = flt(contract.transaction_price) if handed_over else opening_revenue
		closing_cost = flt(estimated_unit_cost) if handed_over else opening_cost
	else:
		frappe.throw(_("Revenue Contract {0} has no Revenue Recognition Method set.").format(contract.name))

	# A contract already fully recognised (or ahead of this run for any other
	# reason) is never walked backwards -- a re-run is a no-op, not a reversal.
	closing_revenue = max(closing_revenue, opening_revenue)
	closing_cost = max(closing_cost, opening_cost)

	invoiced = invoiced_to_date(contract.sale_contract, as_of)

	line = doc.append("lines", {})
	line.revenue_contract = contract.name
	line.estimated_unit_cost = estimated_unit_cost
	line.invoiced_to_date = invoiced
	line.opening_cumulative_revenue = opening_revenue
	line.revenue_this_period = closing_revenue - opening_revenue
	line.closing_cumulative_revenue = closing_revenue
	line.opening_cumulative_cost_of_sales = opening_cost
	line.cost_of_sales_this_period = closing_cost - opening_cost
	line.closing_cumulative_cost_of_sales = closing_cost
	line.contract_asset_liability_balance = invoiced - closing_revenue


def _status_for(transaction_price, cumulative_revenue) -> str:
	if flt(transaction_price) and flt(cumulative_revenue) >= flt(transaction_price):
		return "Fully Recognised"
	if flt(cumulative_revenue) > 0:
		return "In Progress"
	return "Pending Computation"


def _get_or_create_company_account(
	company: str, field_name: str, account_name: str, parent_group_name: str, account_type: str
) -> str:
	"""Same lazy get-or-create shape as
	services.invoicing._get_or_create_contract_liability_account(), generalised
	to the other three accounts this engine needs."""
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


def _revenue_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "revenue_account", "Revenue - Property Sales", "Direct Income", "Income Account"
	)


def _cost_of_sales_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "cost_of_sales_account", "Cost of Sales - Property Construction", "Direct Expenses", "Cost of Goods Sold"
	)


def _construction_wip_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "construction_wip_account", "Construction Work in Progress", "Fixed Assets", "Capital Work in Progress"
	)


def _contract_asset_account(company: str) -> str:
	return _get_or_create_company_account(
		company, "contract_asset_account", "Contract Asset", "Current Assets", "Current Asset"
	)


def post(doc) -> None:
	"""On submit: post the revenue leg and the cost-of-sales leg as one
	Journal Entry each, then push each line's closing balances onto its
	Revenue Contract so the next run's opening balances are correct."""
	company = None
	revenue_entries = []
	cost_entries = []

	for line in doc.lines:
		contract = frappe.get_doc("Revenue Contract", line.revenue_contract)
		company = company or _get_company_for_contract(contract)

		if flt(line.revenue_this_period):
			pre_run_balance = flt(line.invoiced_to_date) - flt(line.opening_cumulative_revenue)
			liability_portion = max(min(flt(line.revenue_this_period), pre_run_balance), 0.0)
			asset_portion = flt(line.revenue_this_period) - liability_portion
			revenue_entries.append((contract, liability_portion, asset_portion, flt(line.revenue_this_period)))

		if flt(line.cost_of_sales_this_period):
			cost_entries.append((contract, flt(line.cost_of_sales_this_period)))

		contract.db_set("cumulative_revenue_recognized", line.closing_cumulative_revenue)
		contract.db_set("cumulative_cost_of_sales_recognized", line.closing_cumulative_cost_of_sales)
		contract.db_set("estimated_unit_cost", line.estimated_unit_cost)
		contract.db_set("percent_complete", doc.percent_complete)
		contract.db_set("status", _status_for(contract.transaction_price, line.closing_cumulative_revenue))

	if not company:
		return

	if revenue_entries:
		doc.db_set("revenue_journal_entry", _post_revenue_journal_entry(company, doc, revenue_entries))
	if cost_entries:
		doc.db_set("cost_of_sales_journal_entry", _post_cost_of_sales_journal_entry(company, doc, cost_entries))


def _post_revenue_journal_entry(company: str, doc, entries: list) -> str:
	revenue_account = _revenue_account(company)
	liability_account = _get_or_create_contract_liability_account(company)
	asset_account = _contract_asset_account(company)

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = doc.period_end_date
	je.user_remark = _("Revenue recognised by Revenue Run {0} ({1}).").format(doc.name, doc.building)

	for contract, liability_portion, asset_portion, total in entries:
		if liability_portion:
			je.append(
				"accounts",
				{"account": liability_account, "debit_in_account_currency": liability_portion, "property_unit": contract.unit},
			)
		if asset_portion:
			je.append(
				"accounts",
				{"account": asset_account, "debit_in_account_currency": asset_portion, "property_unit": contract.unit},
			)
		je.append(
			"accounts", {"account": revenue_account, "credit_in_account_currency": total, "property_unit": contract.unit}
		)

	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


def _post_cost_of_sales_journal_entry(company: str, doc, entries: list) -> str:
	cost_of_sales_account = _cost_of_sales_account(company)
	wip_account = _construction_wip_account(company)

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = doc.period_end_date
	je.user_remark = _("Cost of sales recognised by Revenue Run {0} ({1}).").format(doc.name, doc.building)

	for contract, amount in entries:
		je.append(
			"accounts", {"account": cost_of_sales_account, "debit_in_account_currency": amount, "property_unit": contract.unit}
		)
		je.append(
			"accounts", {"account": wip_account, "credit_in_account_currency": amount, "property_unit": contract.unit}
		)

	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


def unpost(doc) -> None:
	"""On cancel: cancel both Journal Entries (reversing, not deleting, the
	GL impact) and roll every contract's cumulative balances/status back to
	what they were before this run."""
	for name in (doc.revenue_journal_entry, doc.cost_of_sales_journal_entry):
		if name:
			_cancel_journal_entry(name)

	previous_percent = _previous_run_percent_complete(doc.building, doc.period_end_date, exclude=doc.name)

	for line in doc.lines:
		contract = frappe.get_doc("Revenue Contract", line.revenue_contract)
		contract.db_set("cumulative_revenue_recognized", line.opening_cumulative_revenue)
		contract.db_set("cumulative_cost_of_sales_recognized", line.opening_cumulative_cost_of_sales)
		contract.db_set("percent_complete", previous_percent)
		contract.db_set("status", _status_for(contract.transaction_price, line.opening_cumulative_revenue))


def _cancel_journal_entry(name: str) -> None:
	je = frappe.get_doc("Journal Entry", name)
	if je.docstatus == 1:
		je.cancel()


def _previous_run_percent_complete(building: str, period_end_date, exclude: str) -> float:
	rows = frappe.get_all(
		"Revenue Run",
		filters={"building": building, "docstatus": 1, "period_end_date": ["<", period_end_date], "name": ["!=", exclude]},
		fields=["percent_complete"],
		order_by="period_end_date desc",
		limit=1,
	)
	return rows[0].percent_complete if rows else 0.0
