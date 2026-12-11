"""Phase 5: IFRS 15 / SLFRS 15 Revenue Run support -- reading the inputs the
monthly run needs (an estimated total cost per building, and cost actually
incurred to date), never the recognition itself (that's services/revenue_run.py).

Revenue Run's job is to *read* GL data, not to post the construction spend --
any Journal Entry/Purchase Invoice tagged with the Building Accounting
Dimension (registered in Phase 1) already produces the GL shape this needs,
however those entries got there. Until the Construction module (BOQ/Progress
Claims) exists, that means a plain hand-posted Journal Entry; once it does,
the same entries arrive automatically from Progress Claims instead -- no
rework here.

"Excluding land & uninstalled materials" (docs/BUILD_PROMPT.md 4.6) is
approximated with the Account.is_construction_cost checkbox below rather than
real inventory/BOQ tracking of what has actually been built into the
structure -- an account for land or warehoused-but-unused materials is simply
never flagged, so it's excluded by construction, not by inference. Correct
once Phase 6 exists; approximate but honest until then, same discipline as
floorplan.py/sunlight.py's stated simplifications.
"""

import frappe
from frappe.utils import flt, getdate, today


def _latest(doctype: str, as_of, filters: dict | None = None) -> str | None:
	as_of = getdate(as_of or today())
	filters = dict(filters or {})
	filters["effective_from"] = ["<=", as_of]
	rows = frappe.get_all(doctype, filters=filters, fields=["name"], order_by="effective_from desc", limit=1)
	return rows[0].name if rows else None


def get_cost_estimate(building: str, as_of=None):
	"""The Project Cost Estimate active for `building` on `as_of` (default:
	today), or None if no estimate has an effective_from on or before that
	date -- never a guessed total."""
	name = _latest("Project Cost Estimate", as_of, filters={"building": building})
	return frappe.get_doc("Project Cost Estimate", name) if name else None


def cost_incurred_to_date(building: str, as_of=None) -> float:
	"""Sum of debit - credit, across every GL Entry carrying this Building's
	Accounting Dimension value and posted against an `is_construction_cost`
	Account, on or before `as_of` (default: today)."""
	as_of = getdate(as_of or today())
	accounts = frappe.get_all("Account", filters={"is_construction_cost": 1}, pluck="name")
	if not accounts:
		return 0.0

	net = frappe.db.sql(
		"""
		select sum(debit) - sum(credit)
		from `tabGL Entry`
		where building = %(building)s
		  and account in %(accounts)s
		  and posting_date <= %(as_of)s
		  and is_cancelled = 0
		""",
		{"building": building, "accounts": accounts, "as_of": as_of},
	)[0][0]
	return flt(net)


def percent_complete(building: str, as_of=None) -> float | None:
	"""Cost incurred to date over the building's estimated total cost,
	clamped to [0, 1]. None (never a guessed number) if there's no cost
	estimate yet for this building as of this date."""
	estimate = get_cost_estimate(building, as_of)
	if not estimate or not estimate.total_estimated_cost:
		return None

	ratio = cost_incurred_to_date(building, as_of) / flt(estimate.total_estimated_cost)
	return max(0.0, min(1.0, ratio))
