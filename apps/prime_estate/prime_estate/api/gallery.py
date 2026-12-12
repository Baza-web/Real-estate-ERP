import frappe
from frappe.utils import today

CHANNEL_FIELD = {
	"Internal": "rights_internal",
	"Website": "rights_website",
	"Social": "rights_social",
	"Ads": "rights_ads",
}

ARTISTS_IMPRESSION_DISCLAIMER = "Images are artist's impressions."


@frappe.whitelist()
def get_eligible_media(project=None, project_product=None, channel="Website", tag=None):
	"""The media picker every content surface (website, Creative Hub, brochures, quote
	PDFs) must use. Only Approved items whose usage rights cover the requested channel,
	aren't expired, and — where people appear — have consent, are returned.
	"""
	rights_field = CHANNEL_FIELD.get(channel)
	if not rights_field:
		frappe.throw(f"Unknown channel: {channel}")

	filters = {
		"status": "Approved for use",
		rights_field: 1,
	}
	if project:
		filters["project"] = project
	if project_product:
		filters["project_product"] = project_product

	items = frappe.get_all(
		"Gallery Item",
		filters=filters,
		fields=[
			"name", "image", "title", "media_type", "room_type", "free_tags",
			"is_artists_impression", "people_present", "consent_reference",
			"rights_expiry", "is_hero", "sort_order",
		],
		order_by="is_hero desc, sort_order asc",
	)

	today_str = today()
	eligible = []
	for item in items:
		if item.rights_expiry and item.rights_expiry < today_str:
			continue
		if item.people_present and not item.consent_reference:
			continue
		if tag and tag.lower() not in (item.free_tags or "").lower():
			continue

		item["disclaimer"] = ARTISTS_IMPRESSION_DISCLAIMER if item.is_artists_impression else None
		eligible.append(item)

	return eligible
