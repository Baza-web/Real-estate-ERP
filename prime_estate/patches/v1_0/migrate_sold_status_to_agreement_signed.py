"""Phase 1 replaced Property Unit.status's "Sold" option with the fuller
Section 4.1 pipeline (... -> Booked -> Agreement Signed -> Registered ->
Handed Over), and "Sold" is no longer a key in
services/unit_status.TRANSITIONS. Any unit that was already "Sold" before
this upgrade is left carrying a value outside the new Select options and
outside the state graph entirely -- nothing stops writing it directly here
(unlike application code, which always goes through
services/unit_status.transition()), but each change is still logged to Unit
Status Log for the same audit trail an ordinary transition would produce.

"Agreement Signed" is the closest equivalent: like "Sold" it meant the sale
was committed, but title hadn't necessarily transferred yet, which matches
"Agreement Signed" (pre-"Registered") rather than "Registered" or "Handed
Over".
"""

import frappe


def execute():
	units = frappe.get_all("Property Unit", filters={"status": "Sold"}, pluck="name")

	for unit in units:
		frappe.db.set_value("Property Unit", unit, "status", "Agreement Signed")
		frappe.get_doc(
			{
				"doctype": "Unit Status Log",
				"unit": unit,
				"old_status": "Sold",
				"new_status": "Agreement Signed",
				"user": frappe.session.user,
			}
		).insert(ignore_permissions=True)

	frappe.db.commit()
