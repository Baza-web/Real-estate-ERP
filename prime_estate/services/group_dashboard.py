"""Phase 7c: Group Dashboard -- read-only aggregation across every project,
the group-wide counterpart to Phase 4c's per-project Project Dashboard.

Every function here only reads; none of them change state, so none need the
"service functions own every state change" discipline -- they lean on the
doctypes/services that already do: Revenue Run/Revenue Run Line (the same
source Phase 5e's Revenue Waterfall report reads, not a re-derivation of
Revenue Run's own math), services.revenue.cost_incurred_to_date() and
services.construction's BOQ/Variation Order helpers for the budget side, and
Commission Entry's own status machine (services.commission.py) for what's
actually outstanding.

Every aggregate is global by design (no building/project filter) -- that's
the one thing Project Dashboard can't already show.
"""

import frappe
from frappe.utils import add_months, flt, getdate, today

from prime_estate.services import construction, revenue, sales_kpis

SOLD_STATUSES = ("Agreement Signed", "Registered", "Handed Over")


def units_sold_summary() -> dict:
	"""{"sold": n, "total": n} across every active Property Unit, group-wide."""
	total = frappe.db.count("Property Unit", {"active": 1})
	sold = frappe.db.count("Property Unit", {"active": 1, "status": ["in", SOLD_STATUSES]})
	return {"sold": sold, "total": total}


def revenue_recognised_ytd(as_of=None) -> float:
	"""Sum of Revenue Run Line.revenue_this_period across every submitted
	Revenue Run (any building) whose period_end_date falls in as_of's
	calendar year -- the same rows Phase 5e's Revenue Waterfall report
	reads, just summed across buildings and restricted to the year instead
	of grouped by building/month."""
	as_of = getdate(as_of or today())
	total = frappe.db.sql(
		"""
		select sum(rrl.revenue_this_period)
		from `tabRevenue Run` rr
		inner join `tabRevenue Run Line` rrl on rrl.parent = rr.name
		where rr.docstatus = 1
		  and year(rr.period_end_date) = %(year)s
		""",
		{"year": as_of.year},
	)[0][0]
	return flt(total)


def _all_buildings() -> list[str]:
	return frappe.get_all("Building", pluck="name")


def _budget_for_building(building: str, as_of) -> float:
	"""Current budget for the whole building (every cost code), not one cost
	code at a time the way services.construction.current_budget() does --
	the latest BOQ's own item total, plus every Variation Order on/before
	as_of regardless of cost code."""
	boq = construction.get_boq(building, as_of)
	boq_total = flt(sum(flt(item.amount) for item in boq.items)) if boq else 0.0
	variations = frappe.get_all(
		"Variation Order",
		filters={"building": building, "effective_from": ["<=", as_of]},
		pluck="revised_amount",
	)
	return boq_total + flt(sum(flt(v) for v in variations))


def construction_spend_vs_budget(as_of=None) -> dict:
	"""{"spend": x, "budget": y} across every Building that has a BOQ --
	spend reuses services.revenue.cost_incurred_to_date() (the exact GL
	query Phase 5/6 already rely on), budget sums each building's current
	budget (BOQ + Variation Orders)."""
	as_of = getdate(as_of or today())
	spend = 0.0
	budget = 0.0
	for building in _all_buildings():
		if not construction.get_boq(building, as_of):
			continue
		spend += revenue.cost_incurred_to_date(building, as_of)
		budget += _budget_for_building(building, as_of)
	return {"spend": spend, "budget": budget}


def sales_targets_for_period(period: str | None = None) -> list[dict]:
	"""One row per Sales Target whose period matches -- the same source of
	truth as Phase 6c's Sales Target vs Actual report, via
	services.sales_kpis.actual_for_period(), sorted worst-to-target first so
	a dashboard panel can flag who's behind. `period` defaults to the
	current calendar month ("YYYY-MM"): Sales Target is a plain per-month
	record (services/sales_kpis.py's own docstring), not a quarter one, so
	"this quarter" from the mockup is approximated as "this month" here --
	honest about what the data model actually supports, not a guessed
	quarterly rollup."""
	period = period or getdate(today()).strftime("%Y-%m")
	targets = frappe.get_all(
		"Sales Target",
		filters={"period": period},
		fields=["sales_executive", "development_project"],
	)

	rows = []
	for target in targets:
		kpis = sales_kpis.actual_for_period(target.sales_executive, period, target.development_project or None)
		rows.append({"sales_executive": target.sales_executive, "period": period, **kpis})

	rows.sort(key=lambda r: r["pct_of_target"] if r["pct_of_target"] is not None else -1)
	return rows


def commission_payable_outstanding() -> float:
	"""Sum of Commission Entry.commission_amount still Approved (earned,
	not yet paid) -- Pending isn't payable yet, Paid and Void are already
	settled/moot, so neither belongs in "outstanding"."""
	rows = frappe.get_all("Commission Entry", filters={"status": "Approved"}, pluck="commission_amount")
	return flt(sum(flt(r) for r in rows))


def revenue_vs_construction_by_month(as_of=None, months: int = 6) -> list[dict]:
	"""[{"month": "YYYY-MM", "revenue": x, "construction_spend": y}, ...]
	for the `months` calendar months ending with as_of's month (oldest
	first) -- across every building, so it correctly buckets a window that
	spans a year boundary (e.g. Nov/Dec of one year into Jan/Feb/.. of the
	next) rather than resetting at January."""
	as_of = getdate(as_of or today())
	window_start = add_months(as_of.replace(day=1), -(months - 1))

	revenue_rows = frappe.db.sql(
		"""
		select date_format(rr.period_end_date, '%%Y-%%m') as month, sum(rrl.revenue_this_period) as amount
		from `tabRevenue Run` rr
		inner join `tabRevenue Run Line` rrl on rrl.parent = rr.name
		where rr.docstatus = 1 and rr.period_end_date >= %(start)s
		group by month
		""",
		{"start": window_start},
		as_dict=True,
	)
	revenue_by_month = {row.month: flt(row.amount) for row in revenue_rows}

	accounts = frappe.get_all("Account", filters={"is_construction_cost": 1}, pluck="name")
	spend_by_month = {}
	if accounts:
		spend_rows = frappe.db.sql(
			"""
			select date_format(posting_date, '%%Y-%%m') as month, sum(debit) - sum(credit) as amount
			from `tabGL Entry`
			where account in %(accounts)s
			  and posting_date >= %(start)s
			  and is_cancelled = 0
			group by month
			""",
			{"accounts": accounts, "start": window_start},
			as_dict=True,
		)
		spend_by_month = {row.month: flt(row.amount) for row in spend_rows}

	result = []
	for i in range(months):
		month_date = add_months(window_start, i)
		key = month_date.strftime("%Y-%m")
		result.append(
			{
				"month": key,
				"revenue": revenue_by_month.get(key, 0.0),
				"construction_spend": spend_by_month.get(key, 0.0),
			}
		)
	return result


def _activity_rows(
	doctype: str, date_field: str, amount_field: str | None, status_field: str | None, extra_filters: dict, limit: int
) -> list[dict]:
	fields = ["name", f"{date_field} as activity_date"]
	if amount_field:
		fields.append(f"{amount_field} as amount")
	if status_field:
		fields.append(f"{status_field} as status")

	filters = dict(extra_filters)
	if frappe.get_meta(doctype).is_submittable:
		filters["docstatus"] = 1

	rows = frappe.get_all(doctype, filters=filters, fields=fields, order_by=f"{date_field} desc", limit=limit)
	for row in rows:
		row["doctype"] = doctype
		row.setdefault("amount", None)
		row.setdefault("status", None)
		# Commission Entry's date_field is "modified" (a datetime) while
		# every other source's is a plain Date -- normalise to date so the
		# merged sort below never compares a datetime against a date.
		row["activity_date"] = getdate(row["activity_date"]) if row["activity_date"] else None
	return rows


def recent_activity(limit: int = 10) -> list[dict]:
	"""Most recent `limit` records across Sale Contract, Commission Entry,
	Progress Claim, Retention Release, Revenue Run and Purchase Order,
	newest first -- submitted only where the doctype is submittable, and
	never a Void Commission Entry (settled/moot, not real activity)."""
	sources = [
		("Sale Contract", "contract_date", "agreed_price", None, {}),
		("Commission Entry", "modified", "commission_amount", "status", {"status": ["!=", "Void"]}),
		("Progress Claim", "period_end_date", "certified_value", None, {}),
		("Retention Release", "release_date", "release_amount", None, {}),
		("Revenue Run", "period_end_date", "total_estimated_cost", None, {}),
		("Purchase Order", "transaction_date", "grand_total", "status", {}),
	]
	rows = []
	for doctype, date_field, amount_field, status_field, extra_filters in sources:
		rows.extend(_activity_rows(doctype, date_field, amount_field, status_field, extra_filters, limit))

	rows.sort(key=lambda r: r["activity_date"] or getdate("1900-01-01"), reverse=True)
	return rows[:limit]
