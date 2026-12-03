"""Channel-aware Gallery Item picker.

Only Approved items whose usage rights cover the requested channel, whose
rights haven't expired, and -- when people appear in the shot -- that have
an unexpired consent record, are ever returned. Nothing in the Creative Hub
(Phase 3b+) exists yet, but this is the single surface it will call through,
same as the public project page's hero-image selection does today.
"""

import frappe
from frappe.utils import getdate, nowdate

#: Broader rights cover narrower uses: an item cleared for Ads may also be
#: used on Social/Website/Internal; an Internal-only item may not.
CHANNEL_RANK = {"Internal": 0, "Website": 1, "Social": 2, "Ads": 3}

FIELDS = [
	"name",
	"project",
	"project_product",
	"property_unit",
	"media_type",
	"image",
	"video_url",
	"usage_rights",
	"usage_rights_expiry",
	"is_artist_impression",
	"has_people",
	"consent",
	"room_type",
	"time_of_day",
	"orientation",
	"free_tags",
	"is_hero",
	"sort_order",
]


def get_gallery_items(
	project: str | None = None,
	project_product: str | None = None,
	channel: str | None = None,
	room_type: str | None = None,
	tag: str | None = None,
	limit: int = 50,
) -> list[dict]:
	filters = {"status": "Approved for Use"}
	if project:
		filters["project"] = project
	if project_product:
		filters["project_product"] = project_product
	if room_type:
		filters["room_type"] = room_type

	items = frappe.get_all(
		"Gallery Item",
		filters=filters,
		fields=FIELDS,
		order_by="is_hero desc, sort_order asc, creation desc",
		limit_page_length=limit,
	)

	today = getdate(nowdate())
	result = []
	for item in items:
		if channel and CHANNEL_RANK.get(item.usage_rights, -1) < CHANNEL_RANK.get(channel, 99):
			continue
		if item.usage_rights_expiry and getdate(item.usage_rights_expiry) < today:
			continue
		if item.has_people:
			if not item.consent:
				continue
			consent_expiry = frappe.db.get_value("Media Consent", item.consent, "expires_on")
			if consent_expiry and getdate(consent_expiry) < today:
				continue
		if tag and tag not in (item.free_tags or ""):
			continue
		result.append(item)
	return result
