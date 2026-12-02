import frappe

no_cache = 1


def get_context(context):
	slug = (frappe.form_dict.get("slug") or "").strip("/")
	project = frappe.db.get_value(
		"Development Project",
		{"route": f"projects/{slug}", "published": 1, "explorer_enabled": 1},
		["name", "project_name", "route", "tagline", "og_image", "hero_image"],
		as_dict=True,
	)
	if not slug or not project:
		frappe.local.flags.redirect_location = "/projects"
		raise frappe.Redirect
	context.project = project
	context.title = f"{project.project_name} in 3D"
	context.body_class = "pe-site pe-explore-page"
	context.full_width = True
	context.metatags = {
		"title": context.title,
		"description": f"Explore {project.project_name} in 3D with live unit availability.",
		"image": project.og_image or project.hero_image,
	}
	return context
