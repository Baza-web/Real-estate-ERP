import frappe
from frappe.utils import cint

from prime_estate.estate_catalogue.doctype.development_project.development_project import rendition_url
from prime_estate.services.picker import get_pickable_media

no_cache = 1


def get_context(context):
	context.title = "Our projects"
	context.body_class = "pe-site"
	context.full_width = True
	context.disclaimer = frappe.get_cached_doc("Catalogue Settings").artists_impression_disclaimer
	projects = frappe.get_all(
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
	context.any_ai = False
	for p in projects:
		media = [
			m
			for m in get_pickable_media(p.name, "Website", limit=20)
			if m.media_type not in ("Document", "Floor Plan")
		]
		cover = next((m for m in media if cint(m.is_hero)), None) or (media[0] if media else None)
		p.cover_url = rendition_url(cover, "4:5") if cover else p.hero_image
		if cover and cint(cover.artists_impression):
			context.any_ai = True
	context.projects = projects
	return context
