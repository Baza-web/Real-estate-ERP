import frappe

from prime_estate.services import explorer, picker


def get_context(context):
	slug = frappe.form_dict.get("slug")
	exists = frappe.db.exists("Development Project", {"name": slug, "published": 1})
	if not exists:
		frappe.throw(frappe._("Project not found."), frappe.DoesNotExistError)

	context.no_cache = 1
	project = explorer.public_project(slug)
	context.project = project
	context.title = project["project_name"]
	context.gallery = picker.get_gallery_items(project=slug, channel="Website", limit=12)
	context.products = frappe.get_all(
		"Project Product",
		filters={"project": slug, "active": 1},
		fields=[
			"name",
			"product_name",
			"category",
			"bedrooms",
			"bathrooms",
			"area_carpet_min",
			"area_carpet_max",
			"plot_extent_perches_min",
			"plot_extent_perches_max",
			"price_from",
			"price_to",
			"available_units",
			"total_units",
			"floor_plan_image",
		],
		order_by="price_from asc",
	)
