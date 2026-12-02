# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, getdate
from frappe.website.website_generator import WebsiteGenerator

from prime_estate.services.picker import get_pickable_media
from prime_estate.services.pricing import refresh_project


class DevelopmentProject(WebsiteGenerator):
	website = frappe._dict(condition_field="published", page_title_field="project_name")

	def autoname(self):
		self.name = self.project_name.strip()

	def validate(self):
		self.validate_dates()
		self.validate_location()
		self.validate_erp_project()
		self.set_route()
		if not self.meta_title:
			self.meta_title = self.project_name

	def on_update(self):
		# keep computed commercials correct if units exist (e.g. after rename)
		if not self.flags.in_insert:
			refresh_project(self.name)

	def set_route(self):
		if not self.route:
			self.route = "projects/" + self.scrub(self.project_name)
		self.route = self.route.strip("/.")[:139]

	def validate_dates(self):
		if self.launch_date and self.expected_completion:
			if getdate(self.expected_completion) < getdate(self.launch_date):
				frappe.throw(_("Expected completion can't be before the launch date."))

	def validate_location(self):
		if self.latitude and not (-90 <= self.latitude <= 90):
			frappe.throw(_("Latitude must be between -90 and 90."))
		if self.longitude and not (-180 <= self.longitude <= 180):
			frappe.throw(_("Longitude must be between -180 and 180."))
		if self.site_boundary_geojson:
			try:
				geo = frappe.parse_json(self.site_boundary_geojson)
			except Exception:
				frappe.throw(_("Site boundary must be valid GeoJSON."))
			if not isinstance(geo, dict) or "type" not in geo:
				frappe.throw(_("Site boundary must be a GeoJSON object with a 'type'."))

	def validate_erp_project(self):
		if self.erp_project and self.company:
			project_company = frappe.db.get_value("Project", self.erp_project, "company")
			if project_company and project_company != self.company:
				frappe.throw(
					_("ERPNext Project {0} belongs to {1}, not {2}.").format(
						self.erp_project, project_company, self.company
					)
				)

	# ------------------------------------------------------------------ website
	def get_context(self, context):
		context.no_cache = 1
		context.show_sidebar = False
		context.full_width = True
		context.body_class = "pe-site"
		context.title = self.meta_title or self.project_name
		context.metatags = {
			"title": context.title,
			"description": self.meta_description or self.short_description or self.tagline,
			"image": self.og_image or self.hero_image,
		}
		settings = frappe.get_cached_doc("Catalogue Settings")
		context.disclaimer = settings.artists_impression_disclaimer

		media = get_pickable_media(self.name, "Website", limit=60)
		visual = [m for m in media if m.media_type not in ("Document", "Floor Plan")]
		for m in visual:
			m.full_url = rendition_url(m, "Web")
			m.square_url = rendition_url(m, "1:1")
			m.wide_url = rendition_url(m, "16:9")
			m.portrait_url = rendition_url(m, "4:5")
			m.group = " ".join(gallery_groups(m))
		context.gallery = visual
		context.gallery_filters = [
			g
			for g in ("exterior", "interiors", "amenities", "aerial", "progress", "lifestyle")
			if any(g in m.group.split() for m in visual)
		]
		hero = next((m for m in visual if cint(m.is_hero)), None) or (visual[0] if visual else None)
		context.hero = hero
		context.hero_url = rendition_url(hero, "Web") if hero else self.hero_image
		context.has_artists_impression = any(cint(m.artists_impression) for m in visual)

		products = frappe.get_all(
			"Project Product",
			filters={"project": self.name, "is_active": 1},
			fields=[
				"name",
				"product_name",
				"category",
				"bedrooms",
				"bathrooms",
				"parking_slots",
				"price_from",
				"price_to",
				"currency",
				"availability_label",
				"units_available",
				"units_total",
				"super_area_min",
				"super_area_max",
				"plot_extent_min",
				"plot_extent_max",
				"floor_plan_image",
				"highlights",
				"ideal_buyer",
			],
			order_by="sort_order asc, price_from asc",
		)
		by_product = {}
		for m in visual:
			if m.product and m.product not in by_product:
				by_product[m.product] = m
		for p in products:
			cover = by_product.get(p.name)
			p.cover_url = rendition_url(cover, "4:5") if cover else p.floor_plan_image
			p.cover_is_ai = bool(cover and cint(cover.artists_impression))
			p.sold_pct = (
				round(100 * (p.units_total - p.units_available) / p.units_total) if p.units_total else 0
			)
		context.products = products
		context.show_explorer = bool(cint(self.explorer_enabled) and cint(self.total_units))

		amenity_meta = {
			a.name: a for a in frappe.get_all("Amenity", fields=["name", "icon", "description", "category"])
		}
		context.amenity_meta = amenity_meta
		context.completion_year = getdate(self.expected_completion).year if self.expected_completion else None
		context.parents = [{"route": "projects", "title": _("Projects")}]
		return context


GROUP_BY_ROOM = {
	"Exterior": "exterior",
	"Aerial": "aerial",
	"Neighbourhood": "exterior",
	"Lobby": "interiors",
	"Living": "interiors",
	"Dining": "interiors",
	"Kitchen": "interiors",
	"Bedroom": "interiors",
	"Bathroom": "interiors",
	"Balcony": "interiors",
	"Pool": "amenities",
	"Gym": "amenities",
	"Garden": "amenities",
	"Rooftop": "amenities",
}
GROUP_BY_TYPE = {
	"Drone": "aerial",
	"Site Progress": "progress",
	"Lifestyle": "lifestyle",
	"Event": "lifestyle",
	"Amenity": "amenities",
	"Location": "exterior",
}


def gallery_groups(item):
	groups = set()
	if item.room_type in GROUP_BY_ROOM:
		groups.add(GROUP_BY_ROOM[item.room_type])
	if item.media_type in GROUP_BY_TYPE:
		groups.add(GROUP_BY_TYPE[item.media_type])
	if item.amenity:
		groups.add("amenities")
	return sorted(groups) or ["exterior"]


def rendition_url(item, label, fallback=True):
	"""Jinja helper: URL of a rendition (e.g. '16:9'), falling back to the original file."""
	for r in item.get("renditions") or []:
		if r.rendition == label:
			return r.file_url
	return item.get("file") if fallback else None
