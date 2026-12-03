"""Phase 1: backfill real Building/Floor records from Phase 0's plain
building_label/floor_no fields on Property Unit, and point each unit's new
building/floor Links at them. building_label/floor_no themselves are left
untouched -- they become denormalized back-compat copies kept in sync by
Property Unit.validate() from here on.
"""

import frappe


def execute():
	units = frappe.get_all(
		"Property Unit",
		filters={"building_label": ["is", "set"]},
		fields=["name", "project", "building_label", "floor_no"],
	)

	building_cache: dict[tuple[str, str], str] = {}
	floor_cache: dict[tuple[str, int], str] = {}

	for unit in units:
		if not unit.building_label:
			continue

		building_key = (unit.project, unit.building_label)
		building_name = building_cache.get(building_key)
		if not building_name:
			building_name = frappe.db.get_value(
				"Building", {"project": unit.project, "building_name": unit.building_label}
			)
			if not building_name:
				building = frappe.new_doc("Building")
				building.project = unit.project
				building.building_name = unit.building_label
				building.insert(ignore_permissions=True)
				building_name = building.name
			building_cache[building_key] = building_name

		floor_no = unit.floor_no or 0
		floor_key = (building_name, floor_no)
		floor_name = floor_cache.get(floor_key)
		if not floor_name:
			floor_name = frappe.db.get_value("Floor", {"building": building_name, "floor_no": floor_no})
			if not floor_name:
				floor = frappe.new_doc("Floor")
				floor.building = building_name
				floor.floor_no = floor_no
				floor.insert(ignore_permissions=True)
				floor_name = floor.name
			floor_cache[floor_key] = floor_name

		frappe.db.set_value("Property Unit", unit.name, {"building": building_name, "floor": floor_name})

	frappe.db.commit()
