"""Project structure helpers: Building and Floor records for units."""

import frappe
from frappe.utils import cint


def ensure_building(project, building_name, building_type="Tower"):
	name = frappe.db.get_value("Building", {"project": project, "building_name": building_name})
	if name:
		return name
	doc = frappe.get_doc(
		{
			"doctype": "Building",
			"project": project,
			"building_name": building_name,
			"building_type": building_type,
		}
	)
	doc.flags.ignore_permissions = True
	return doc.insert().name


def ensure_floor(building, floor_number):
	floor_number = cint(floor_number)
	name = frappe.db.get_value("Floor", {"building": building, "floor_number": floor_number})
	if name:
		return name
	doc = frappe.get_doc({"doctype": "Floor", "building": building, "floor_number": floor_number})
	doc.flags.ignore_permissions = True
	return doc.insert().name


def place(project, building_name=None, floor_number=None):
	"""Return {"building": ..., "floor_ref": ...} for a unit, creating the records when missing."""
	out = {}
	if building_name:
		out["building"] = ensure_building(project, building_name)
		if floor_number:
			out["floor_ref"] = ensure_floor(out["building"], floor_number)
	return out
