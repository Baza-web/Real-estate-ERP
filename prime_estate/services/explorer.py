"""The only path through which unit/project data reaches a guest.

Rule: public/guest-facing code must only ever return data by calling
public_unit()/public_project() below (or an equally narrow function) --
never serialize a full Property Unit/Development Project document to a
guest. Nothing here ever returns list_price for a non-Available unit,
internal notes, or anything about who holds/booked a unit (Phase 0 has no
such data yet, but this boundary is where Phase 1+ holds/customer links
must keep being filtered out).
"""

import frappe
from frappe.utils import flt

from prime_estate.services import floorplan, structure, sunlight


def public_project(project: str) -> dict:
	doc = frappe.get_cached_doc("Development Project", project)
	if not doc.published:
		frappe.throw(frappe._("This project is not published."), frappe.PermissionError)

	return {
		"slug": doc.name,
		"project_name": doc.project_name,
		"project_type": doc.project_type,
		"status": doc.status,
		"tagline": doc.tagline,
		"short_description": doc.short_description,
		"description_en": doc.description_en,
		"city": doc.city,
		"district": doc.district,
		"map_location": doc.map_location,
		"why_location": doc.why_location,
		"nearby_places": [
			{"place_name": p.place_name, "category": p.category, "distance_km": p.distance_km}
			for p in doc.nearby_places
		],
		"land_extent_perches": doc.land_extent_perches,
		"total_units": doc.total_units,
		"available_units": doc.available_units,
		"price_from": flt(doc.price_from),
		"price_to": flt(doc.price_to),
		"foreign_buyer_eligible": bool(doc.foreign_buyer_eligible),
		"foreign_buyer_notes": doc.foreign_buyer_notes,
		"amenities": [
			{
				"amenity": a.amenity,
				"description": a.description,
				"image": a.image,
			}
			for a in doc.amenities
		],
		"selling_points": [{"title": s.title, "description": s.description} for s in doc.selling_points],
		"faqs": [{"question": f.question, "answer": f.answer} for f in doc.faqs],
		"video_links": [
			{"title": v.title, "video_type": v.video_type, "url": v.url} for v in doc.video_links
		],
		"hero_image": doc.hero_image,
		"explorer_enabled": bool(doc.explorer_enabled),
		"masterplan_geojson": doc.masterplan_geojson,
	}


def public_unit(unit) -> dict:
	doc = unit if hasattr(unit, "as_dict") else frappe.get_doc("Property Unit", unit)
	is_available = doc.status == "Available"
	return {
		"name": doc.name,
		"unit_code": doc.unit_code,
		"project": doc.project,
		"project_product": doc.project_product,
		"building_label": doc.building_label,
		"floor_no": doc.floor_no,
		"status": doc.status,
		"area_carpet": doc.area_carpet,
		"area_internal": doc.area_internal,
		"area_super": doc.area_super,
		"plot_extent_perches": doc.plot_extent_perches,
		"frontage_ft": doc.frontage_ft,
		"facing": doc.facing,
		"view_tags": doc.view_tags,
		"is_corner": bool(doc.is_corner),
		"parking_slots": doc.parking_slots,
		# Only the currently-available list price is ever public -- a unit
		# that moves on to Held/Reserved/Booked/Sold/Blocked stops showing a
		# price to guests, same as Section B's rule about hidden prices.
		"list_price": flt(doc.list_price) if is_available else None,
		"mesh_name": doc.mesh_name,
		"svg_element_id": doc.svg_element_id,
		"geojson": doc.geojson,
		"sun_exposure": sunlight.estimate_sun_exposure(doc.project, doc.facing),
	}


def get_masterplan(project: str) -> dict:
	plots = structure.get_plots(project)
	return {
		"plots": [public_unit(p.name) for p in plots],
	}


def get_building_layout(project: str) -> list[dict]:
	towers = structure.get_towers(project)
	return [
		{
			"building_label": tower["building_label"],
			"floors": [
				{
					"floor_no": floor["floor_no"],
					"units": [public_unit(u.name) for u in floor["units"]],
				}
				for floor in tower["floors"]
			],
		}
		for tower in towers
	]


def get_floor_units(project: str, building_label: str, floor_no: int) -> list[dict]:
	for tower in structure.get_towers(project):
		if tower["building_label"] != building_label:
			continue
		for floor in tower["floors"]:
			if floor["floor_no"] == floor_no:
				return [public_unit(u.name) for u in floor["units"]]
	return []


@frappe.whitelist(allow_guest=True)
def get_explorer_data(slug: str) -> dict:
	"""The single public entry point behind /explore/<slug>."""
	project = public_project(slug)
	if not project["explorer_enabled"]:
		frappe.throw(frappe._("The explorer is not enabled for this project."))

	unit_for_floorplan = frappe.get_all(
		"Property Unit",
		filters={"project": slug, "active": 1},
		fields=["project_product"],
		limit_page_length=1,
	)
	sample_floor_plan = None
	if unit_for_floorplan:
		sample_floor_plan = floorplan.get_floor_plan(unit_for_floorplan[0].project_product)

	return {
		"project": project,
		"towers": get_building_layout(slug),
		"masterplan": get_masterplan(slug),
		"sample_floor_plan": sample_floor_plan,
	}


@frappe.whitelist(allow_guest=True)
def get_version(slug: str) -> int:
	"""Guest-safe polling endpoint: a single integer that changes whenever any
	unit on this project transitions. The explorer bundle polls this every
	~4s and only refetches get_explorer_data when the number moves -- guests
	never get a realtime push (see "Lessons already learned": anonymous
	visitors get version polling, realtime push is for signed-in staff only).
	Signed-in staff get frappe.publish_realtime("unit_status", ...) directly
	from services/unit_status.transition() instead; there is no staff-facing
	explorer screen yet to listen for it (docs/PHASE1_PLAN.md, deviation 5).

	Backed by a plain redis counter (bumped in unit_status.transition()), not
	a modified-time lookup -- two transitions inside the same second would be
	indistinguishable by timestamp alone.
	"""
	if not frappe.db.get_value("Development Project", slug, "published"):
		frappe.throw(frappe._("Project not found."), frappe.DoesNotExistError)

	raw = frappe.cache.get(frappe.cache.make_key(f"explorer-version:{slug}"))
	return int(raw or 0)


@frappe.whitelist(allow_guest=True)
def get_unit(unit_code: str) -> dict:
	"""Guest-safe single-unit lookup for the explorer's unit panel."""
	name = frappe.db.get_value("Property Unit", {"unit_code": unit_code, "active": 1}, "name")
	if not name:
		frappe.throw(frappe._("Unit not found."), frappe.DoesNotExistError)
	project = frappe.db.get_value("Property Unit", name, "project")
	if not frappe.db.get_value("Development Project", project, "published"):
		frappe.throw(frappe._("Unit not found."), frappe.DoesNotExistError)
	return public_unit(name)
