"""Phase 4d: surfaces a Property Unit's walkthrough video(s) and photos for the
desk form dashboard. Gallery Item has carried `media_type`/`video_url` since
Phase 0 but nothing ever read them -- this wires them into the Property Unit
form only. Desk-only (staff); the public Explorer/portal already build their
own curated dicts per the guest-data boundary rule and are untouched by this.
"""

import frappe


@frappe.whitelist()
def get_unit_media(property_unit: str) -> dict:
	frappe.has_permission("Property Unit", "read", doc=property_unit, throw=True)

	videos = frappe.get_all(
		"Gallery Item",
		filters={
			"property_unit": property_unit,
			"media_type": "Video",
			"status": "Approved for Use",
		},
		fields=["name", "video_url"],
		order_by="is_hero desc, sort_order asc",
	)
	photos = frappe.get_all(
		"Gallery Item",
		filters={
			"property_unit": property_unit,
			"media_type": ["!=", "Video"],
			"status": "Approved for Use",
			"image": ["is", "set"],
		},
		fields=["name", "image"],
		order_by="is_hero desc, sort_order asc",
		limit_page_length=12,
	)
	return {"videos": videos, "photos": photos}
