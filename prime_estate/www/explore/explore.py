import frappe


def get_context(context):
	slug = frappe.form_dict.get("slug")
	project = frappe.db.get_value(
		"Development Project",
		{"name": slug, "published": 1, "explorer_enabled": 1},
		["name", "project_name"],
		as_dict=True,
	)
	if not project:
		frappe.throw(frappe._("This project's explorer is not available."), frappe.DoesNotExistError)

	context.no_cache = 1
	context.no_sidebar = 1
	context.slug = project.name
	context.project_name = project.project_name
	context.title = f"Explore {project.project_name}"
