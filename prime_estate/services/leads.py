"""Phase 9a: the public website's own lead-capture form -- before this, the
site had zero way for a visitor to leave contact details (every CTA just
linked deeper into the site). Reuses the Site Visit doctype Phase 2b already
built and Phase 2f's Lead Source Mapping, rather than inventing a parallel
"Enquiry" doctype -- a public enquiry *is* a prospective site visit request
from the business's point of view, and staff already work Site Visit records
end to end (lead_source routing, Hosted By, status).
"""

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, getdate, nowdate

WEBSITE_LEAD_SOURCE = "Website"


@frappe.whitelist(allow_guest=True)
def submit_enquiry(
	project: str,
	prospect_name: str,
	phone: str,
	email: str | None = None,
	preferred_date: str | None = None,
	message: str | None = None,
	unit_code: str | None = None,
) -> dict:
	"""Guest-safe: creates a Site Visit request against a published project.
	Returns only a bare confirmation -- never the created doc back to the
	guest, per the guest-data boundary (a guest has no business reading back
	a Site Visit record, their own or anyone else's)."""
	if not frappe.db.get_value("Development Project", {"name": project, "published": 1}):
		frappe.throw(_("Project not found."), frappe.DoesNotExistError)

	prospect_name = (prospect_name or "").strip()
	phone = (phone or "").strip()
	if not prospect_name or not phone:
		frappe.throw(_("Please share your name and phone number."))

	if preferred_date:
		scheduled_on = get_datetime(f"{getdate(preferred_date)} 10:00:00")
	else:
		# No preferred date given -- still a required field on Site Visit, so
		# default a few days out rather than forcing a guest to pick an exact
		# date just to say "whenever suits."
		scheduled_on = get_datetime(f"{add_days(nowdate(), 3)} 10:00:00")

	doc = frappe.new_doc("Site Visit")
	doc.project = project
	doc.prospect_name = prospect_name[:140]
	doc.phone = phone[:40]
	doc.email = (email or "").strip()[:140] or None
	doc.scheduled_on = scheduled_on
	if message:
		doc.feedback = message.strip()[:2000]
	if unit_code:
		# Phase 9b: the Explorer's unit-panel CTA passes this along. A stale
		# unit_code (deleted/deactivated unit, or one from a different
		# project than the enquiry's own) is silently dropped rather than
		# failing the whole enquiry -- same "guest gets a clean nothing"
		# tolerance as get_unit()/get_contract_status() elsewhere.
		unit_name = frappe.db.get_value("Property Unit", {"unit_code": unit_code, "active": 1}, "name")
		if unit_name and frappe.db.get_value("Property Unit", unit_name, "project") == project:
			doc.unit = unit_name
	if frappe.db.exists("Lead Source Mapping", WEBSITE_LEAD_SOURCE):
		doc.lead_source = WEBSITE_LEAD_SOURCE
	doc.insert(ignore_permissions=True)

	return {"ok": True}
