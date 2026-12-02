"""Channel-aware media picker (BUILD_PROMPT 3A "How the gallery feeds content").

Posts, carousels, reels, blogs, brochures and the website may only use gallery items that are:
- Approved (not Uploaded or Archived)
- licensed for that channel (use_website / use_social / use_ads; Internal always allowed)
- not past their rights expiry date
- consented, when people appear (social & ads; website too, to be safe)
- big enough, for Ads
"""

import frappe
from frappe.utils import add_days, cint, getdate, today

CHANNEL_FLAG = {
	"Website": "use_website",
	"Social": "use_social",
	"Ads": "use_ads",
	"WhatsApp": "use_social",
	"Email": "use_website",
	"Brochure": "use_website",
	"Print": "use_website",
	"Internal": "use_internal",
}

PICKER_FIELDS = [
	"name",
	"title",
	"media_type",
	"file",
	"video_url",
	"project",
	"product",
	"unit",
	"amenity",
	"room_type",
	"time_of_day",
	"orientation",
	"artists_impression",
	"people_present",
	"consent_obtained",
	"is_hero",
	"sort_order",
	"width",
	"height",
	"low_resolution",
	"usage_count",
	"last_used_on",
	"rights_expiry",
	"use_internal",
	"use_website",
	"use_social",
	"use_ads",
	"status",
]


def rejection_reason(item, channel):
	"""Return None if `item` may be used on `channel`, else a human-readable reason."""
	if channel not in CHANNEL_FLAG:
		frappe.throw(f"Unknown channel {channel}")
	if item.status != "Approved":
		return "Not approved yet" if item.status == "Uploaded" else "Archived"
	if channel != "Internal" and not cint(item.get(CHANNEL_FLAG[channel])):
		return f"No usage rights for {channel}"
	if item.rights_expiry and getdate(item.rights_expiry) < getdate(today()):
		return "Usage rights expired"
	if cint(item.people_present) and not cint(item.consent_obtained) and channel != "Internal":
		return "People in image without consent"
	if channel == "Ads" and cint(item.low_resolution):
		return "Resolution too low for Ads"
	return None


def get_pickable_media(project, channel, product=None, media_type=None, room_type=None, limit=200):
	filters = {"project": project, "status": "Approved"}
	if product:
		filters["product"] = product
	if media_type:
		filters["media_type"] = media_type
	if room_type:
		filters["room_type"] = room_type

	items = frappe.get_all(
		"Gallery Item",
		filters=filters,
		fields=PICKER_FIELDS,
		order_by="is_hero desc, sort_order asc, creation desc",
		limit=limit * 3,
	)
	settings = frappe.get_cached_doc("Catalogue Settings")
	disclaimer = settings.artists_impression_disclaimer
	recent = recent_usage_counts([i.name for i in items], cint(settings.reuse_warning_days or 30))
	warn_at = cint(settings.reuse_warning_count or 3)

	out = []
	for item in items:
		if rejection_reason(item, channel):
			continue
		item.renditions = frappe.get_all(
			"Gallery Rendition",
			filters={"parent": item.name, "parenttype": "Gallery Item"},
			fields=["rendition", "file_url", "width", "height"],
			order_by="idx asc",
		)
		item.disclaimer = disclaimer if cint(item.artists_impression) else None
		item.recent_uses = recent.get(item.name, 0)
		item.reuse_warning = (
			f"Used {item.recent_uses}× in the last {cint(settings.reuse_warning_days or 30)} days"
			if item.recent_uses >= warn_at
			else None
		)
		out.append(item)
		if len(out) >= limit:
			break

	# fresh items first when everything else is equal: push over-used items to the end
	out.sort(key=lambda i: (-cint(i.is_hero), 1 if i.reuse_warning else 0, cint(i.sort_order)))
	return out


def recent_usage_counts(item_names, days):
	if not item_names:
		return {}
	rows = frappe.get_all(
		"Gallery Usage",
		filters={"gallery_item": ["in", item_names], "used_on": [">=", add_days(today(), -days)]},
		fields=["gallery_item", {"COUNT": "*", "as": "uses"}],
		group_by="gallery_item",
	)
	return {r.gallery_item: cint(r.uses) for r in rows}


def record_usage(gallery_item, channel, reference_doctype=None, reference_name=None, notes=None):
	item = frappe.get_doc("Gallery Item", gallery_item)
	reason = rejection_reason(item, channel)
	if reason:
		frappe.throw(f"{gallery_item} can't be used on {channel}: {reason}")
	usage = frappe.get_doc(
		{
			"doctype": "Gallery Usage",
			"gallery_item": gallery_item,
			"channel": channel,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"notes": notes,
		}
	).insert()
	return usage.name
