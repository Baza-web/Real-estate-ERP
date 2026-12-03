"""Rule: unit status changes only ever go through transition() below --
never write Property Unit.status directly.

Phase 0's transition() only validates the enum and writes the field; Phase 1
replaces the body with the guarded machine (DB row lock + Redis lock, one
active hold per unit, hold expiry, an insert-only Unit Status Log) behind
this exact same signature, so Phase 1 does not need to touch any call site.
"""

import frappe

from prime_estate.project_catalogue.doctype.property_unit.property_unit import STATUSES


def transition(
	unit: str,
	new_status: str,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
) -> None:
	if new_status not in STATUSES:
		frappe.throw(frappe._("Invalid unit status: {0}").format(new_status))

	frappe.db.set_value("Property Unit", unit, "status", new_status)
	frappe.get_doc("Property Unit", unit)._recompute_parents()

	# reference_doctype/reference_name are accepted now (and already used by
	# demo data) so Phase 1's Unit Status Log can start recording them without
	# changing this function's signature.
	frappe.logger("prime_estate.unit_status").info(
		{
			"unit": unit,
			"new_status": new_status,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
		}
	)
