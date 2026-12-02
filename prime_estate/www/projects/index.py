import frappe

no_cache = 1


def get_context(context):
	context.title = "Our projects"
	context.projects = frappe.get_all(
		"Development Project",
		filters={"published": 1},
		fields=[
			"name",
			"project_name",
			"project_type",
			"status",
			"city",
			"district",
			"tagline",
			"hero_image",
			"price_from",
			"currency",
			"available_units",
			"total_units",
			"route",
		],
		order_by="launch_date desc, creation desc",
	)
	return context
