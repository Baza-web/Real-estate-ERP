"""Floor Plan Model for the 3D explorer.

A Project Product can store its real layout as JSON in `floor_plan_model`:

    {"w": 9.2, "d": 7.8,                       # metres
     "rooms":   [{"name": "Living", "type": "living", "x": 0, "y": 2.8, "w": 4.6, "d": 5.0}, ...],
     "doors":   [{"axis": "h", "x": 0.3, "y": 0, "len": 0.95}, ...],    # gaps in walls
     "windows": [{"axis": "h", "x": 5.2, "y": 7.8, "len": 2.0}, ...]}

Room types: living, kitchen, foyer, bedroom, bath, hall, utility, balcony. `y = 0` is the entrance
side and `y = d` the facade. Until a real plan is entered, `default_plan` produces an indicative
layout from the product's bedrooms, bathrooms and area, flagged `generated` so the UI can say so.
"""

import math

import frappe
from frappe.utils import cint, flt

SQFT_TO_SQM = 0.092903
ROOM_TYPES = {"living", "kitchen", "foyer", "bedroom", "bath", "hall", "utility", "balcony"}


def r2(v):
	return round(float(v), 2)


def get_plan(product):
	"""Return the product's plan: the stored model when valid, else an indicative one. None for plots."""
	if product.get("category") == "Plot":
		return None
	stored = parse_plan(product.get("floor_plan_model"))
	return stored or default_plan(product)


def parse_plan(raw):
	if not raw:
		return None
	try:
		data = frappe.parse_json(raw)
	except Exception:
		return None
	if not isinstance(data, dict) or not isinstance(data.get("rooms"), list) or not data["rooms"]:
		return None
	rooms = []
	for room in data["rooms"]:
		try:
			x, y, w, d = (flt(room[k]) for k in ("x", "y", "w", "d"))
		except KeyError, TypeError:
			return None
		if w <= 0 or d <= 0:
			return None
		rtype = room.get("type") if room.get("type") in ROOM_TYPES else "living"
		rooms.append(
			{
				"name": str(room.get("name") or rtype.title())[:40],
				"type": rtype,
				"x": r2(x),
				"y": r2(y),
				"w": r2(w),
				"d": r2(d),
			}
		)

	def gaps(key):
		out = []
		for g in data.get(key) or []:
			if isinstance(g, dict) and g.get("axis") in ("h", "v") and flt(g.get("len")) > 0:
				out.append({"axis": g["axis"], "x": r2(g.get("x")), "y": r2(g.get("y")), "len": r2(g["len"])})
		return out

	inside = [r for r in rooms if r["type"] != "balcony"] or rooms
	return {
		"w": r2(data.get("w") or max(r["x"] + r["w"] for r in inside)),
		"d": r2(data.get("d") or max(r["y"] + r["d"] for r in inside)),
		"rooms": rooms,
		"doors": gaps("doors"),
		"windows": gaps("windows"),
		"generated": False,
	}


def default_plan(product):
	beds = max(0, cint(product.get("bedrooms")))
	baths = max(1, cint(product.get("bathrooms")))
	sqft = flt(product.get("super_area_min")) or flt(product.get("carpet_area_min")) or (450 + 330 * beds)
	area = max(26.0, sqft * SQFT_TO_SQM * 0.86)  # internal area in m²
	ratio = 1.1 + 0.2 * beds
	D = r2(math.sqrt(area / ratio))
	W = r2(area / D)
	Db = r2(D * 0.36)  # service band on the entrance side
	rooms, doors, windows = [], [], []

	def room(name, rtype, x0, y0, x1, y1):
		rooms.append(
			{"name": name, "type": rtype, "x": r2(x0), "y": r2(y0), "w": r2(x1 - x0), "d": r2(y1 - y0)}
		)

	def gap(target, axis, x, y, length):
		target.append({"axis": axis, "x": r2(x), "y": r2(y), "len": r2(length)})

	if beds == 0:
		f1, k1 = r2(W * 0.3), r2(W * 0.68)
		room("Living & sleeping", "living", 0, Db, W, D)
		room("Entrance", "foyer", 0, 0, f1, Db)
		room("Kitchen", "kitchen", f1, 0, k1, Db)
		room("Bathroom", "bath", k1, 0, W, Db)
		gap(doors, "h", 0.25, 0, 0.95)
		gap(doors, "h", 0.15, Db, f1 - 0.3)
		gap(doors, "h", f1 + 0.15, Db, k1 - f1 - 0.3)
		gap(doors, "h", k1 + 0.25, Db, 0.75)
		room("Balcony", "balcony", 0, D, W * 0.6, D + 1.5)
		gap(doors, "h", W * 0.1, D, W * 0.4)
		gap(windows, "h", W * 0.66, D, W * 0.28)
	else:
		HALL = 1.15
		unit = W / (1.35 + beds)
		edges = [r2(1.35 * unit + i * unit) for i in range(beds)] + [W]
		Wl = edges[0]
		f1 = r2(Wl * 0.38)
		room("Living & dining", "living", 0, Db, Wl, D)
		room("Entrance", "foyer", 0, 0, f1, Db)
		room("Kitchen", "kitchen", f1, 0, Wl, Db)
		room("Hall", "hall", Wl, Db, W, Db + HALL)
		gap(doors, "h", 0.25, 0, 0.95)  # front door
		gap(doors, "h", 0.15, Db, f1 - 0.3)  # entrance → living (open)
		gap(doors, "h", f1 + 0.15, Db, Wl - f1 - 0.3)  # kitchen → living (open)
		gap(doors, "v", Wl, Db + 0.12, HALL - 0.24)  # living → hall
		room("Balcony", "balcony", 0, D, Wl, D + 1.5)
		gap(doors, "h", Wl * 0.15, D, Wl * 0.7)  # sliding doors to the balcony
		for i in range(beds):
			x0, x1 = edges[i], edges[i + 1]
			room("Master bedroom" if i == 0 else f"Bedroom {i + 1}", "bedroom", x0, Db + HALL, x1, D)
			gap(doors, "h", x0 + 0.3, Db + HALL, 0.85)
			gap(windows, "h", x0 + (x1 - x0) * 0.2, D, (x1 - x0) * 0.6)
			if i < baths:
				split = r2(x0 + (x1 - x0) * 0.6)
				room("Bathroom" if i else "Master bath", "bath", x0, 0, split, Db)
				gap(doors, "h", x0 + 0.25, Db, 0.75)
				room("Utility" if i == 0 else "Store", "utility", split, 0, x1, Db)
				gap(doors, "h", split + 0.15, Db, min(0.75, x1 - split - 0.3))
			else:
				room("Store", "utility", x0, 0, x1, Db)
				gap(doors, "h", x0 + 0.3, Db, 0.8)
	return {"w": W, "d": D, "rooms": rooms, "doors": doors, "windows": windows, "generated": True}
