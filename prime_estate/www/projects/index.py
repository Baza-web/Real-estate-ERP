import frappe


def get_context(context):
	context.no_cache = 1
	context.title = "Projects"

	# Phase 9a: a simple ?type=/?city= filter -- distinct values computed
	# from published projects only, so the filter never offers a choice that
	# would return zero results.
	context.project_types = frappe.get_all(
		"Development Project",
		filters={"published": 1},
		pluck="project_type",
		distinct=True,
		order_by="project_type",
	)
	context.cities = [
		c
		for c in frappe.get_all(
			"Development Project",
			filters={"published": 1},
			pluck="city",
			distinct=True,
			order_by="city",
		)
		if c
	]

	selected_type = frappe.form_dict.get("type")
	selected_city = frappe.form_dict.get("city")
	context.selected_type = selected_type or ""
	context.selected_city = selected_city or ""

	filters = {"published": 1}
	if selected_type:
		filters["project_type"] = selected_type
	if selected_city:
		filters["city"] = selected_city

	context.projects = frappe.get_all(
		"Development Project",
		filters=filters,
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
