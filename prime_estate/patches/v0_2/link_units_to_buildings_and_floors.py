"""Phase 1: units used free-text `building` and a floor number. Create Building and Floor
records from those values and link every unit to them."""

import frappe
from frappe.utils import cint

from prime_estate.services.structure import ensure_building, ensure_floor


def execute():
	units = frappe.get_all("Property Unit", fields=["name", "project", "building", "floor", "floor_ref"])
	for u in units:
		if not u.building:
			continue
		if frappe.db.exists("Building", u.building):  # already migrated
			building, building_name = u.building, frappe.db.get_value("Building", u.building, "building_name")
		else:
			building_name = u.building
			building = ensure_building(u.project, building_name)
		values = {"building": building, "building_name": building_name}
		if cint(u.floor) and not u.floor_ref:
			values["floor_ref"] = ensure_floor(building, u.floor)
		frappe.db.set_value("Property Unit", u.name, values, update_modified=False)
