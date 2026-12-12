import frappe


def get_context(context):
	context.no_cache = 1
	context.projects = frappe.get_all(
		"Development Project",
		filters={"published": 1},
		fields=["name", "project_name", "slug", "project_type", "status", "city", "price_from", "tagline"],
		order_by="launch_date desc",
	)
	return context
