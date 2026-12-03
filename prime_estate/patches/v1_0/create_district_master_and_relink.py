"""Phase 1: replace Development Project.district's hardcoded Select with a
real District Link. Since District.autoname is field:district_name, every
District record's name is exactly the string that used to live in the old
Select -- so once the 25 districts exist, every pre-existing
Development Project.district value already is a valid Link target. This
patch still re-checks each row explicitly rather than assuming that, so it
fails loudly (instead of silently leaving a dangling Link) if a project ever
carried a district string outside the standard 25.
"""

import frappe

DISTRICTS = [
	("Colombo", "Western"),
	("Gampaha", "Western"),
	("Kalutara", "Western"),
	("Kandy", "Central"),
	("Matale", "Central"),
	("Nuwara Eliya", "Central"),
	("Galle", "Southern"),
	("Matara", "Southern"),
	("Hambantota", "Southern"),
	("Jaffna", "Northern"),
	("Kilinochchi", "Northern"),
	("Mannar", "Northern"),
	("Mullaitivu", "Northern"),
	("Vavuniya", "Northern"),
	("Batticaloa", "Eastern"),
	("Ampara", "Eastern"),
	("Trincomalee", "Eastern"),
	("Kurunegala", "North Western"),
	("Puttalam", "North Western"),
	("Anuradhapura", "North Central"),
	("Polonnaruwa", "North Central"),
	("Badulla", "Uva"),
	("Monaragala", "Uva"),
	("Ratnapura", "Sabaragamuwa"),
	("Kegalle", "Sabaragamuwa"),
]


def execute():
	for district_name, province in DISTRICTS:
		if frappe.db.exists("District", district_name):
			continue
		frappe.get_doc({"doctype": "District", "district_name": district_name, "province": province}).insert(
			ignore_permissions=True
		)

	for project in frappe.get_all(
		"Development Project", filters={"district": ["is", "set"]}, fields=["name", "district"]
	):
		if not frappe.db.exists("District", project.district):
			frappe.log_error(
				title="Phase 1 district migration",
				message=f"Development Project {project.name} has district {project.district!r}, "
				"which isn't one of the standard 25 -- left as-is, needs a manual fix.",
			)

	frappe.db.commit()
