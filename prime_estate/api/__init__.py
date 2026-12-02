"""Whitelisted endpoints used by the Desk, the Creative Hub (Phase 3b) and the Unit Explorer (Phase 3)."""

import frappe

from prime_estate.services import explorer, picker


@frappe.whitelist()
def get_pickable_media(project, channel, product=None, media_type=None, room_type=None, limit=200):
	frappe.has_permission("Development Project", "read", project, throw=True)
	frappe.has_permission("Gallery Item", "read", throw=True)
	return picker.get_pickable_media(
		project, channel, product=product, media_type=media_type, room_type=room_type, limit=int(limit)
	)


@frappe.whitelist(methods=["POST"])
def record_usage(gallery_item, channel, reference_doctype=None, reference_name=None, notes=None):
	frappe.has_permission("Gallery Usage", "create", throw=True)
	return picker.record_usage(gallery_item, channel, reference_doctype, reference_name, notes)


@frappe.whitelist()
def project_summary(project):
	"""Compact project + products payload for sales tools and the Explorer."""
	frappe.has_permission("Development Project", "read", project, throw=True)
	doc = frappe.get_doc("Development Project", project)
	products = frappe.get_all(
		"Project Product",
		filters={"project": project, "is_active": 1},
		fields=[
			"name",
			"product_name",
			"product_code",
			"category",
			"bedrooms",
			"bathrooms",
			"price_from",
			"price_to",
			"currency",
			"units_total",
			"units_available",
			"availability_label",
		],
		order_by="sort_order asc, price_from asc",
	)
	return {
		"name": doc.name,
		"project_type": doc.project_type,
		"status": doc.status,
		"city": doc.city,
		"district": doc.district,
		"currency": doc.currency,
		"price_from": doc.price_from,
		"total_units": doc.total_units,
		"available_units": doc.available_units,
		"sold_percent": doc.sold_percent,
		"route": doc.route if doc.published else None,
		"products": products,
	}


@frappe.whitelist(methods=["POST"])
def reprocess_gallery_item(name):
	frappe.has_permission("Gallery Item", "write", name, throw=True)
	from prime_estate.services.media import enqueue_processing

	frappe.db.set_value("Gallery Item", name, "processing_status", "Pending", update_modified=False)
	enqueue_processing(name)
	return "queued"


@frappe.whitelist(allow_guest=True)
def explorer_data(project):
	"""Public payload for the 3D explorer: units with public status, products and interior ideas."""
	return explorer.get_explorer_data(project)


@frappe.whitelist(allow_guest=True)
def explorer_status(project):
	"""Light payload polled by the 3D explorer to keep availability live."""
	return explorer.get_explorer_status(project)


@frappe.whitelist(allow_guest=True)
def explorer_version(project):
	"""Change stamp for the 3D explorer's fast polling."""
	return explorer.get_explorer_version(project)
