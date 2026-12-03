import frappe


def get_context(context):
	context.no_cache = 1
	context.title = "Projects"
	context.projects = frappe.get_all(
		"Development Project",
		filters={"published": 1},
		fields=[
			"name",
			"project_name",
			"project_type",
			"status",
			"tagline",
			"city",
			"district",
			"hero_image",
			"price_from",
			"price_to",
			"available_units",
			"total_units",
		],
		order_by="modified desc",
	)
