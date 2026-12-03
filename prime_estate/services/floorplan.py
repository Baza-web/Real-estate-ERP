"""Phase 0 floor plans are procedurally generated placeholders only.

The real `floorplan_engine` (Section 5.1 of the build prompt, ported from
House3D) is Phase 3 scope, built from real architect plans/IFC/GLB imports.
This module exists purely so the Phase 0 explorer has *something* to render
for "furnished 3D floor plan" -- a deterministic rectangle-per-room layout
derived from the product's bedroom/bathroom/balcony counts. Phase 3 replaces
this module wholesale; callers only need get_floor_plan() to keep working.
"""

import frappe

ROOM_SIZES_M = {
	"Living": (4.2, 4.0),
	"Kitchen": (2.6, 3.0),
	"Bedroom": (3.0, 3.4),
	"Bathroom": (1.8, 2.2),
	"Balcony": (2.2, 1.4),
}

SQM_TO_SQFT = 10.7639


def get_floor_plan(project_product: str) -> dict:
	doc = frappe.get_cached_doc("Project Product", project_product)
	rooms = []
	cursor_x = 0.0

	def add_room(room_type):
		nonlocal cursor_x
		width, depth = ROOM_SIZES_M[room_type]
		rooms.append(
			{
				"room_type": room_type,
				"x": round(cursor_x, 2),
				"y": 0.0,
				"w": width,
				"h": depth,
			}
		)
		cursor_x += width

	add_room("Living")
	add_room("Kitchen")
	for _ in range(max(int(doc.bedrooms or 1), 1)):
		add_room("Bedroom")
	for _ in range(max(int(doc.bathrooms or 1), 1)):
		add_room("Bathroom")
	if doc.balconies:
		add_room("Balcony")

	total_area_sqm = sum(r["w"] * r["h"] for r in rooms)
	return {
		"project_product": project_product,
		"generated": True,
		"disclaimer": (
			"Procedurally generated placeholder layout for the Unit Explorer -- "
			"not the architect's actual floor plan."
		),
		"rooms": rooms,
		"total_width_m": round(cursor_x, 2),
		"total_depth_m": max((r["h"] for r in rooms), default=0),
		"total_area_sqft": round(total_area_sqm * SQM_TO_SQFT, 1),
	}
