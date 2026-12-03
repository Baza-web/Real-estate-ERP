"""Phase 2f: resolves which sales team member a lead's own marketing channel
(Lead Source Mapping) suggests as the agent to host it.

Deliberately not a doc_event -- see docs/PHASE2_PLAN.md 2f, this is a
suggestion the Site Visit desk form fills in when Lead Source is picked
(public/js/site_visit.js), not a value enforced on save. Staff can always
reassign Hosted By afterwards.
"""

import frappe


@frappe.whitelist()
def resolve_agent(lead_source: str | None = None) -> str | None:
	if not lead_source:
		return None
	return frappe.db.get_value(
		"Lead Source Mapping", {"name": lead_source, "active": 1}, "default_agent"
	)
