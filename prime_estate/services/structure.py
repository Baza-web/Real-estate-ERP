"""Phase 0 structure: derives a logical building/floor layout from
Property Unit's plain `building_label`/`floor_no` fields, since the real
Building/Floor DocTypes are Phase 1 ("Foundation") scope. The explorer's
tower/plot grouping goes through this module so Phase 1 only has to change
this file, not every caller.
"""

from collections import defaultdict, namedtuple

import frappe

ProjectCounts = namedtuple("ProjectCounts", ["total_units", "available_units"])


def project_counts(project: str) -> ProjectCounts:
	rows = frappe.get_all(
		"Property Unit",
		filters={"project": project, "active": 1},
		fields=["status"],
	)
	total = len(rows)
	available = sum(1 for r in rows if r.status == "Available")
	return ProjectCounts(total_units=total, available_units=available)


def get_towers(project: str) -> list[dict]:
	"""Units that carry a building_label, grouped into towers -> floors."""
	units = frappe.get_all(
		"Property Unit",
		filters={"project": project, "active": 1},
		fields=[
			"name",
			"building_label",
			"floor_no",
			"unit_code",
			"status",
			"mesh_name",
			"project_product",
		],
	)

	towers: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
	for unit in units:
		if not unit.building_label:
			continue
		towers[unit.building_label][unit.floor_no or 0].append(unit)

	return [
		{
			"building_label": building_label,
			"floors": [
				{"floor_no": floor_no, "units": towers[building_label][floor_no]}
				for floor_no in sorted(towers[building_label].keys())
			],
		}
		for building_label in sorted(towers.keys())
	]


def get_plots(project: str) -> list[dict]:
	"""Units with no building_label are standalone plots/villas on the masterplan."""
	units = frappe.get_all(
		"Property Unit",
		filters={"project": project, "active": 1},
		fields=[
			"name",
			"unit_code",
			"status",
			"geojson",
			"mesh_name",
			"plot_extent_perches",
			"building_label",
			"project_product",
		],
	)
	return [u for u in units if not u.building_label]
