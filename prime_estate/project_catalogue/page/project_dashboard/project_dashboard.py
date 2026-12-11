"""Phase 4c: per-project unit counts/values by status, in any currency.

Respects User Permissions automatically (Phase 4a) -- frappe.has_permission
below throws for a Sales Executive not granted this project, and the
Development Project Link field in the page's own picker is filtered by the
same mechanism, so a scoped user never even sees a project they can't open.

Value for a status is list_price, except for the "sold" statuses, where the
unit's actual Sale Contract.agreed_price is used when one exists (truer than
list_price once a discount's been agreed) -- falling back to list_price only
if a unit is in a sold status with no submitted contract yet (a data gap,
not a guess).
"""

import frappe
from frappe.utils import flt

from prime_estate.services import fx

SOLD_STATUSES = ("Agreement Signed", "Registered", "Handed Over")
IN_PROGRESS_STATUSES = ("Held", "Reserved", "Booked")
OTHER_STATUSES = ("Blocked", "Cancelled")
ALL_STATUSES = ("Available", *IN_PROGRESS_STATUSES, *SOLD_STATUSES, *OTHER_STATUSES)


@frappe.whitelist()
def get_summary(project: str, currency: str = "LKR") -> dict:
	frappe.has_permission("Development Project", "read", doc=project, throw=True)

	units = frappe.get_all(
		"Property Unit",
		filters={"project": project, "active": 1},
		fields=["name", "status", "list_price"],
	)

	agreed_price_by_unit = {}
	sold_unit_names = [u.name for u in units if u.status in SOLD_STATUSES]
	if sold_unit_names:
		for row in frappe.get_all(
			"Sale Contract",
			filters={"unit": ["in", sold_unit_names], "docstatus": 1},
			fields=["unit", "agreed_price"],
			order_by="creation desc",
		):
			agreed_price_by_unit.setdefault(row.unit, flt(row.agreed_price))

	by_status = {status: {"count": 0, "value_lkr": 0.0} for status in ALL_STATUSES}
	for unit in units:
		bucket = by_status.setdefault(unit.status, {"count": 0, "value_lkr": 0.0})
		bucket["count"] += 1
		if unit.status in SOLD_STATUSES:
			value = agreed_price_by_unit.get(unit.name, flt(unit.list_price))
		else:
			value = flt(unit.list_price)
		bucket["value_lkr"] += value

	def converted(value_lkr):
		return value_lkr if currency == "LKR" else fx.convert(value_lkr, currency)

	statuses = [
		{"status": status, "count": by_status[status]["count"], "value": converted(by_status[status]["value_lkr"])}
		for status in ALL_STATUSES
	]

	def group_total(group):
		return {
			"count": sum(by_status[s]["count"] for s in group),
			"value": converted(sum(by_status[s]["value_lkr"] for s in group)),
		}

	return {
		"currency": currency,
		"available": group_total(("Available",)),
		"in_progress": group_total(IN_PROGRESS_STATUSES),
		"sold": group_total(SOLD_STATUSES),
		"statuses": statuses,
		"rate_unavailable": currency != "LKR" and fx.convert(1, currency) is None,
	}
