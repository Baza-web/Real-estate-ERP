"""Phase 0 demo data.

    bench --site <site> execute prime_estate.demo.setup

Creates 3 fictional projects (apartment, land, housing), their products and units, ~60 gallery
items with generated placeholder images (tags, rights and consent examples) and two demo users.
Safe to re-run: existing demo records are skipped. Remove with `prime_estate.demo.teardown`.
"""

import io
import math
import random

import frappe
from frappe.utils import add_days, today
from PIL import Image, ImageDraw, ImageFont

from prime_estate.services.pricing import refresh_all

DEMO_TAG = "demo"
PASSWORD = "Demo@12345"

AMENITIES = [
	("Swimming Pool", "Leisure", "waves"),
	("Gym", "Fitness", "dumbbell"),
	("Rooftop BBQ", "Leisure", "flame"),
	("Kids' Play Area", "Kids", "baby"),
	("24h Security", "Security", "shield-check"),
	("EV Charging", "Sustainability", "plug-zap"),
	("Clubhouse", "Community", "landmark"),
	("Jogging Track", "Fitness", "footprints"),
	("Backup Generator", "Convenience", "zap"),
]

PROJECTS = [
	{
		"project_name": "Lotus Heights Kiribathgoda",
		"project_type": "Apartment",
		"status": "Under Construction",
		"city": "Kiribathgoda",
		"district": "Gampaha",
		"tagline": "Two towers of modern family apartments, 10 km from Colombo",
		"latitude": 6.9781,
		"longitude": 79.9286,
		"land_extent_perches": 320,
		"number_of_buildings": 2,
		"number_of_floors": 10,
		"planned_units": 80,
		"uda_status": "Approved",
		"boi_status": "Approved",
		"foreign_buyer_eligible": 1,
		"amenities": [
			"Swimming Pool",
			"Gym",
			"Rooftop BBQ",
			"Kids' Play Area",
			"24h Security",
			"EV Charging",
		],
		"selling_points": [
			("10 km to Colombo", "Quick access via the Kandy Road and Kadawatha interchange."),
			("Flood-free land", "Elevated site outside flood and landslide zones."),
			("Interest-free instalments", "Pay monthly during construction."),
		],
		"distances": [
			("Colombo Fort", "City", 12, 35),
			("Kadawatha Expressway Entrance", "Highway", 4.5, 10),
			("Kiribathgoda Town", "City", 2, 8),
			("Bandaranaike International Airport", "Airport", 22, 35),
		],
		"faqs": [
			(
				"Can foreigners buy?",
				"Yes. Condominium units can be bought by foreigners with inward remittance.",
			),
			("When is completion?", "Expected handover is in 2028."),
		],
		"products": [
			("Studio", "STU", "Apartment", 0, 1, (420, 460), 18_500_000),
			("1 Bedroom", "1BR", "Apartment", 1, 1, (560, 620), 24_000_000),
			("2 Bedroom", "2BR", "Apartment", 2, 2, (880, 960), 34_500_000),
			("3 Bedroom", "3BR", "Apartment", 3, 2, (1180, 1260), 46_000_000),
			("Penthouse", "PH", "Apartment", 4, 3, (2100, 2300), 92_000_000),
		],
	},
	{
		"project_name": "Palm Grove Estate Kadawatha",
		"project_type": "Land",
		"status": "Launched",
		"city": "Kadawatha",
		"district": "Gampaha",
		"tagline": "Clear-deed residential plots with 20 ft roads",
		"latitude": 7.0012,
		"longitude": 79.9533,
		"land_extent_perches": 900,
		"planned_units": 40,
		"uda_status": "Approved",
		"amenities": ["24h Security", "Jogging Track"],
		"selling_points": [
			("Clear deeds", "Every plot with a clear title and approved survey plan."),
			("Ready to build", "Water and electricity at every plot."),
		],
		"distances": [("Kadawatha Town", "City", 1.5, 5), ("Kadawatha Expressway Entrance", "Highway", 2, 6)],
		"faqs": [("Are bank loans available?", "Yes, partner banks offer loans for these plots.")],
		"products": [
			("Plot – 8 perch", "P8", "Plot", 0, 0, None, 9_600_000),
			("Plot – 10 perch", "P10", "Plot", 0, 0, None, 11_800_000),
			("Plot – 15 perch", "P15", "Plot", 0, 0, None, 17_000_000),
		],
	},
	{
		"project_name": "Coral Villas Negombo",
		"project_type": "Housing",
		"status": "Pre-launch",
		"city": "Negombo",
		"district": "Gampaha",
		"tagline": "Two-storey villas near the beach",
		"latitude": 7.2083,
		"longitude": 79.8358,
		"land_extent_perches": 600,
		"planned_units": 20,
		"uda_status": "Applied",
		"amenities": ["Clubhouse", "Swimming Pool", "24h Security", "Backup Generator"],
		"selling_points": [
			("Near the beach", "A short walk to the coast."),
			("Airport in 15 minutes", "Ideal for diaspora owners visiting often."),
		],
		"distances": [
			("Negombo Beach", "Beach", 1.2, 5),
			("Bandaranaike International Airport", "Airport", 9, 15),
		],
		"faqs": [("Can I rent it out?", "Yes, villas can be rented once handed over.")],
		"products": [
			("Villa Type A", "VA", "Villa", 3, 3, (1850, 1950), 58_000_000),
			("Villa Type B", "VB", "Villa", 4, 4, (2300, 2450), 72_000_000),
		],
	},
]

PALETTES = [
	((31, 58, 95), (244, 201, 93)),
	((30, 90, 80), (230, 230, 210)),
	((120, 60, 40), (250, 220, 180)),
	((40, 40, 70), (180, 200, 255)),
	((70, 100, 40), (230, 240, 190)),
]


def setup():
	frappe.flags.process_media_now = True
	random.seed(42)
	_users()
	_amenities()
	for spec in PROJECTS:
		project = _project(spec)
		products = _products(project, spec)
		_units(project, spec, products)
	refresh_all()
	_hold_history()
	_gallery()
	frappe.db.commit()
	print("Demo ready.")
	print(f"  Catalogue manager: catalogue.manager@example.com / {PASSWORD}")
	print(f"  Creative:          creative@example.com / {PASSWORD}")
	print("  Public pages:      /projects")


def teardown():
	for project in [p["project_name"] for p in PROJECTS]:
		if not frappe.db.exists("Development Project", project):
			continue
		for dt in ("Gallery Usage",):
			for name in frappe.get_all(
				dt,
				filters={
					"gallery_item": ["in", frappe.get_all("Gallery Item", {"project": project}, pluck="name")]
				},
				pluck="name",
			):
				frappe.delete_doc(dt, name, force=True)
		from prime_estate.services.unit_status import purge_unit

		for name in frappe.get_all("Property Unit", filters={"project": project}, pluck="name"):
			purge_unit(name)
		for dt in (
			"Gallery Collection",
			"Shoot Request",
			"Gallery Item",
			"Floor",
			"Building",
			"Project Product",
		):
			for name in frappe.get_all(dt, filters={"project": project}, pluck="name"):
				frappe.delete_doc(dt, name, force=True)
		frappe.delete_doc("Development Project", project, force=True)
	frappe.db.commit()


# ----------------------------------------------------------------------------- builders
def _users():
	for email, first, roles in (
		("catalogue.manager@example.com", "Catalogue Manager", ["Estate Catalogue Manager"]),
		("creative@example.com", "Creative", ["Creative"]),
	):
		if frappe.db.exists("User", email):
			continue
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"send_welcome_email": 0,
				"new_password": PASSWORD,
			}
		)
		user.insert(ignore_permissions=True)
		user.add_roles(*roles)


def _amenities():
	for name, cat, icon in AMENITIES:
		if not frappe.db.exists("Amenity", name):
			frappe.get_doc(
				{"doctype": "Amenity", "amenity_name": name, "category": cat, "icon": icon}
			).insert()


def _project(spec):
	if frappe.db.exists("Development Project", spec["project_name"]):
		return frappe.get_doc("Development Project", spec["project_name"])
	doc = frappe.get_doc(
		{
			"doctype": "Development Project",
			**{
				k: v
				for k, v in spec.items()
				if k not in ("amenities", "selling_points", "distances", "faqs", "products")
			},
			"currency": "LKR",
			"published": 1,
			"brand": "Demo Developer",
			"launch_date": add_days(today(), -120),
			"expected_completion": add_days(today(), 700),
			"short_description": spec["tagline"] + ".",
			"why_location": "Fast-growing suburb with schools, hospitals and supermarkets nearby.",
			"payment_plans_offered": "30% down payment + monthly instalments during construction",
			"amenities": [{"amenity": a} for a in spec["amenities"]],
			"selling_points": [{"title": t, "description": d} for t, d in spec["selling_points"]],
			"distances": [
				{"place": p, "place_type": t, "distance_km": km, "travel_minutes": m}
				for p, t, km, m in spec["distances"]
			],
			"faqs": [{"question": q, "answer": a} for q, a in spec["faqs"]],
		}
	)
	doc.insert()
	return doc


def _products(project, spec):
	out = {}
	for i, (pname, code, cat, beds, baths, area, base_price) in enumerate(spec["products"]):
		name = f"{project.name}-{code}"
		if not frappe.db.exists("Project Product", name):
			doc = {
				"doctype": "Project Product",
				"project": project.name,
				"product_name": pname,
				"product_code": code,
				"category": cat,
				"sort_order": i,
				"currency": "LKR",
				"bedrooms": beds,
				"bathrooms": baths,
				"ideal_buyer": random.choice(["First home", "Family", "Investor", "Diaspora"]),
				"highlights": "Modern finishes\nNatural light\nSecure parking",
				"specifications": [
					{
						"category": "Flooring",
						"item": "Living & bedrooms",
						"detail": "600×600 porcelain tiles",
					},
					{"category": "Kitchen", "item": "Pantry", "detail": "Granite top with hob and hood"},
				],
				"finish_options": [
					{
						"option_name": "Standard tiles",
						"category": "Flooring",
						"upgrade_price": 0,
						"is_default": 1,
					},
					{"option_name": "Timber-look flooring", "category": "Flooring", "upgrade_price": 450_000},
				],
			}
			if area:
				doc.update(
					{
						"super_area_min": area[0],
						"super_area_max": area[1],
						"carpet_area_min": round(area[0] * 0.82),
						"carpet_area_max": round(area[1] * 0.82),
					}
				)
			if cat == "Plot":
				perches = float(code[1:])
				doc.update(
					{
						"plot_extent_min": perches,
						"plot_extent_max": perches + 1,
						"bedrooms": 0,
						"bathrooms": 0,
						"specifications": [],
						"finish_options": [],
					}
				)
			frappe.get_doc(doc).insert()
		out[code] = (name, base_price, area)
	return out


def _units(project, spec, products):
	if frappe.db.exists("Property Unit", {"project": project.name}):
		return
	statuses = ["Available"] * 6 + ["Reserved", "Booked", "Booked", "Agreement Signed", "Registered", "Held"]
	if spec["project_type"] == "Apartment":
		layout = ["STU", "1BR", "2BR", "2BR", "3BR"]
		for tower in ("A", "B"):
			for floor in range(1, 11):
				codes = ["PH", "PH"] if floor == 10 else layout
				for n, code in enumerate(codes, start=1):
					pname, base, area = products[code]
					price = round(base * (1 + 0.012 * (floor - 1)) / 1000) * 1000
					_unit(
						f"LH-{tower}{floor:02d}{n:02d}",
						project.name,
						pname,
						random.choice(statuses),
						price,
						building=f"Tower {tower}",
						floor=floor,
						super_area=random.randint(*area) if area else None,
					)
	elif spec["project_type"] == "Land":
		for n in range(1, 41):
			code = random.choice(["P8", "P8", "P10", "P10", "P15"])
			pname, base, _ = products[code]
			_unit(
				f"PG-{n:03d}",
				project.name,
				pname,
				random.choice(statuses),
				base + random.randint(0, 6) * 100_000,
				plot_extent=float(code[1:]) + random.choice([0, 0.25, 0.5]),
			)
	else:
		for n in range(1, 21):
			code = "VA" if n <= 12 else "VB"
			pname, base, area = products[code]
			_unit(
				f"CV-{n:02d}",
				project.name,
				pname,
				"Available" if n % 4 else "Reserved",
				base + (n % 3) * 500_000,
				super_area=random.randint(*area),
			)


def _unit(code, project, product, status, price, building=None, floor=None, **extra):
	from prime_estate.services.structure import place
	from prime_estate.services.unit_status import advance_to

	doc = frappe.get_doc(
		{
			"doctype": "Property Unit",
			"unit_code": code,
			"project": project,
			"product": product,
			"list_price": price,
			"currency": "LKR",
			**place(project, building, floor),
			**extra,
		}
	).insert()
	if status != "Available":
		advance_to(doc.name, status, reason="Demo data")


def _hold_history():
	"""A few expired and released holds so the audit trail and hold list have something to show."""
	from prime_estate.services.unit_status import expire_holds, transition

	if frappe.db.exists("Unit Hold", {"status": "Expired", "project": PROJECTS[0]["project_name"]}):
		return
	free = frappe.get_all(
		"Property Unit",
		filters={"status": "Available", "project": PROJECTS[0]["project_name"]},
		pluck="name",
		limit=4,
	)
	for unit in free[:3]:
		transition(unit, "hold", reason="Customer deciding between two units", held_for="Demo customer")
	for unit in free[:2]:
		frappe.db.set_value(
			"Unit Hold", {"unit": unit, "status": "Active"}, "expires_at", add_days(today(), -1)
		)
	expire_holds()
	transition(free[2], "release", reason="Customer chose another unit")


# ----------------------------------------------------------------------------- gallery
GALLERY_PLAN = [
	# (media_type, room_type, time, artists_impression, rights, people, consent, status, extra)
	("Render", "Exterior", "Day", 1, ("website", "social", "ads"), 0, 0, "Approved", {"is_hero": 1}),
	("Render", "Exterior", "Night", 1, ("website", "social", "ads"), 0, 0, "Approved", {}),
	("Render", "Living", "Day", 1, ("website", "social"), 0, 0, "Approved", {"product": "2BR"}),
	("Render", "Kitchen", "Day", 1, ("website", "social"), 0, 0, "Approved", {"product": "2BR"}),
	("Render", "Bedroom", "Dusk", 1, ("website", "social", "ads"), 0, 0, "Approved", {"product": "3BR"}),
	(
		"Render",
		"Pool",
		"Dusk",
		1,
		("website", "social", "ads"),
		0,
		0,
		"Approved",
		{"amenity": "Swimming Pool"},
	),
	("Render", "Gym", "Day", 1, ("website",), 0, 0, "Approved", {"amenity": "Gym"}),
	("Drone", "Aerial", "Day", 0, ("website", "social", "ads"), 0, 0, "Approved", {}),
	(
		"Site Progress",
		"Exterior",
		"Day",
		0,
		("social",),
		0,
		0,
		"Approved",
		{"milestone_ref": "Tower A — 5th floor slab"},
	),
	(
		"Site Progress",
		"Exterior",
		"Day",
		0,
		("internal",),
		0,
		0,
		"Uploaded",
		{"milestone_ref": "Tower B — piling"},
	),
	("Lifestyle", "Garden", "Day", 0, ("website", "social"), 1, 1, "Approved", {}),
	(
		"Lifestyle",
		"Rooftop",
		"Dusk",
		0,
		("website", "social", "ads"),
		1,
		0,
		"Approved",
		{},
	),  # people, no consent → hidden
	("Event", "Lobby", "Day", 0, ("social",), 1, 1, "Approved", {}),
	(
		"Location",
		"Neighbourhood",
		"Day",
		0,
		("website", "social"),
		0,
		0,
		"Approved",
		{"rights_expiry": -10},
	),  # expired
	("Photo", "Exterior", "Day", 0, ("website",), 0, 0, "Archived", {}),
	("Floor Plan", None, None, 0, ("website", "social"), 0, 0, "Approved", {"product": "1BR"}),
	("Render", "Balcony", "Day", 1, ("website", "social"), 0, 0, "Uploaded", {"product": "PH"}),
	(
		"Amenity",
		"Rooftop",
		"Night",
		1,
		("website", "social", "ads"),
		0,
		0,
		"Approved",
		{"amenity": "Rooftop BBQ"},
	),
	(
		"Render",
		"Exterior",
		"Day",
		1,
		("website", "social", "ads"),
		0,
		0,
		"Approved",
		{"duplicate_of_first": 1},
	),
	("Photo", "Exterior", "Day", 0, ("website", "social"), 0, 0, "Approved", {"small": 1}),
]


def _gallery():
	if frappe.db.exists("Gallery Item", {"project": PROJECTS[0]["project_name"]}):
		return
	for tag in ("launch", "hero", "family", "investor", "night", "progress", "pool", "view"):
		if not frappe.db.exists("Gallery Tag", tag):
			frappe.get_doc({"doctype": "Gallery Tag", "tag_name": tag}).insert()

	project_codes = {p["project_name"]: [x[1] for x in p["products"]] for p in PROJECTS}
	for p_index, spec in enumerate(PROJECTS):
		project = spec["project_name"]
		first_image = None
		plan = GALLERY_PLAN if p_index == 0 else GALLERY_PLAN[:20]
		for i, (mtype, room, tod, ai, rights, people, consent, status, extra) in enumerate(plan):
			seed = p_index * 100 + i
			if extra.get("duplicate_of_first") and first_image:
				content = _jpeg(_placeholder(seed - i, project, "Exterior", "Day", recompress=True))
			else:
				size = (800, 600) if extra.get("small") else None
				content = _jpeg(_placeholder(seed, project, room or mtype, tod or "", size=size))
			public = int(any(r in rights for r in ("website", "social", "ads")))
			f = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"{project[:12].lower().replace(' ', '-')}-{i:02d}.jpg",
					"content": content,
					"is_private": 0 if public else 1,
				}
			)
			f.insert(ignore_permissions=True)
			product = extra.get("product")
			if product and product not in project_codes[project]:
				product = None
			item = frappe.get_doc(
				{
					"doctype": "Gallery Item",
					"title": f"{project.split()[0]} — {room or mtype} {tod or ''}".strip(),
					"project": project,
					"product": f"{project}-{product}" if product else None,
					"media_type": mtype,
					"room_type": room,
					"time_of_day": tod,
					"file": f.file_url,
					"source": "Architect Render"
					if ai
					else random.choice(["Own Photographer", "Drone Vendor", "Site Engineer"]),
					"artists_impression": ai,
					"use_internal": 1,
					"use_website": int("website" in rights),
					"use_social": int("social" in rights),
					"use_ads": int("ads" in rights),
					"people_present": people,
					"consent_obtained": consent,
					"consent_document": f.file_url if consent else None,
					"amenity": extra.get("amenity"),
					"milestone_ref": extra.get("milestone_ref"),
					"is_hero": extra.get("is_hero", 0),
					"rights_expiry": add_days(today(), extra["rights_expiry"])
					if "rights_expiry" in extra
					else None,
					"tags": [
						{"tag": t} for t in random.sample(["launch", "family", "investor", "view", "pool"], 2)
					],
				}
			)
			item.insert()
			if first_image is None:
				first_image = item.name
			if status != "Uploaded":
				item.reload()
				item.status = status
				item.save()
		_interior_ideas(project, spec, 1000 + p_index * 100)
		# a collection and a shoot request per project
		approved = frappe.get_all(
			"Gallery Item", {"project": project, "status": "Approved"}, pluck="name", limit=6
		)
		frappe.get_doc(
			{
				"doctype": "Gallery Collection",
				"collection_name": f"{project.split()[0]} launch kit",
				"project": project,
				"items": [{"gallery_item": a} for a in approved],
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Shoot Request",
				"project": project,
				"media_type": "Photo",
				"description": "Night shot of the façade with lights on",
				"due_date": add_days(today(), 14),
			}
		).insert()
	# some usage history so reuse warnings show
	hero = frappe.get_all(
		"Gallery Item", {"project": PROJECTS[0]["project_name"], "is_hero": 1}, pluck="name", limit=1
	)
	for d in range(4):
		frappe.get_doc(
			{
				"doctype": "Gallery Usage",
				"gallery_item": hero[0],
				"channel": "Social",
				"used_on": add_days(today(), -3 * d),
				"notes": "Demo post",
			}
		).insert()


SKIES = {
	"Day": [(118, 170, 214), (196, 222, 240), (246, 236, 214)],
	"Dusk": [(38, 44, 84), (196, 108, 92), (247, 190, 120)],
	"Night": [(8, 12, 30), (22, 30, 62), (54, 48, 78)],
}


def _placeholder(seed, project, label, tod, size=None, recompress=False):
	"""Stylised architectural render used as demo media (clearly marked as a placeholder)."""
	if label in INTERIORS and not recompress:
		return _interior(seed, label, tod, size)
	rnd = random.Random(seed)
	w, h = size or (1920, 1280)
	tod = tod if tod in SKIES else rnd.choice(["Day", "Dusk", "Night"])
	top, mid, low = SKIES[tod]
	img = Image.new("RGB", (w, h))
	d = ImageDraw.Draw(img)
	horizon = int(h * 0.72)
	for y in range(horizon):  # sky gradient
		t = y / horizon
		c = [int(top[k] + (mid[k] - top[k]) * min(1, t * 1.4)) for k in range(3)]
		if t > 0.6:
			u = (t - 0.6) / 0.4
			c = [int(c[k] + (low[k] - c[k]) * u) for k in range(3)]
		d.line([(0, y), (w, y)], fill=tuple(c))
	# sun / moon with glow
	sx, sy = (
		int(w * rnd.uniform(0.15, 0.85)),
		int(h * (0.22 if tod == "Day" else 0.5 if tod == "Dusk" else 0.2)),
	)
	glow = (255, 214, 150) if tod != "Night" else (220, 225, 255)
	for r in range(int(h * 0.22), 0, -6):
		a = (1 - r / (h * 0.22)) ** 2
		col = tuple(
			int(img.getpixel((min(w - 1, sx), min(horizon - 1, sy)))[k] * (1 - a) + glow[k] * a)
			for k in range(3)
		)
		d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=col)
	if tod == "Night":
		for _ in range(160):
			x, y = rnd.randint(0, w), rnd.randint(0, int(horizon * 0.7))
			d.point((x, y), fill=(255, 255, 255))
	# distant hills
	hill = tuple(int(c * 0.55) for c in low)
	pts = [(0, horizon)]
	for x in range(0, w + 80, 80):
		pts.append((x, horizon - int(60 + 50 * math.sin(x / 260 + seed) + rnd.randint(0, 20))))
	pts.append((w, horizon))
	d.polygon(pts, fill=hill)
	# towers
	body = (28, 26, 32) if tod != "Day" else (58, 62, 74)
	lit = (255, 205, 120) if tod != "Day" else (170, 200, 225)
	frame = (212, 168, 75)
	cx = int(w * rnd.uniform(0.42, 0.62))
	towers = sorted(
		[
			(
				cx + rnd.randint(-w // 4, w // 4),
				rnd.randint(w // 14, w // 8),
				rnd.randint(int(h * 0.3), int(h * 0.62)),
			)
			for _ in range(rnd.randint(3, 5))
		],
		key=lambda t: -t[2],
	)
	for x, bw, bh in towers:
		x0, y0 = x - bw // 2, horizon - bh
		d.rectangle([x0, y0, x0 + bw, horizon], fill=body)
		d.rectangle([x0, y0, x0 + bw, y0 + 6], fill=frame)
		for wy in range(y0 + 26, horizon - 18, 34):
			for wx in range(x0 + 14, x0 + bw - 18, 28):
				if rnd.random() > (0.45 if tod == "Night" else 0.2):
					d.rectangle([wx, wy, wx + 14, wy + 20], fill=lit)
			d.line([(x0, wy + 26), (x0 + bw, wy + 26)], fill=tuple(min(255, c + 18) for c in body), width=2)
	# water / ground with reflection
	for y in range(horizon, h):
		t = (y - horizon) / (h - horizon)
		for x in range(0, w, 4):
			px = img.getpixel((x, max(0, 2 * horizon - y - 1)))
			dark = tuple(int(px[k] * (0.55 - 0.25 * t)) for k in range(3))
			d.line([(x, y), (x + 3, y)], fill=dark)
	# palms in the foreground
	for _ in range(rnd.randint(2, 4)):
		px = rnd.choice([rnd.randint(0, w // 5), rnd.randint(4 * w // 5, w)])
		top_y = int(h * rnd.uniform(0.35, 0.5))
		d.line([(px, h), (px + rnd.randint(-40, 40), top_y)], fill=(12, 12, 14), width=14)
		tx = px + rnd.randint(-40, 40)
		for ang in range(0, 360, 40):
			ex = tx + int(150 * math.cos(math.radians(ang)))
			ey = top_y + int(70 * math.sin(math.radians(ang))) + 40
			d.line([(tx, top_y), (ex, ey)], fill=(12, 12, 14), width=10)
	try:
		font = ImageFont.load_default(size=max(14, w // 80))
	except TypeError:
		font = ImageFont.load_default()
	d.text((w - 24, h - 24), f"Demo image · {label}", fill=(255, 255, 255), font=font, anchor="rb")
	if recompress:  # same picture, re-saved smaller: should be caught as a duplicate
		img = img.resize((w // 2, h // 2))
	return img


INTERIORS = {"Living", "Kitchen", "Bedroom", "Bathroom", "Dining", "Lobby", "Gym"}
WALLS = [(236, 229, 218), (224, 228, 226), (232, 222, 210), (214, 220, 212), (240, 234, 226)]
ACCENTS = [(161, 98, 7), (47, 93, 67), (58, 80, 120), (150, 70, 60), (90, 80, 70)]


def _interior(seed, label, tod, size=None):
	"""Stylised interior render (room, window, furniture) used as demo "interior ideas"."""
	rnd = random.Random(seed * 7 + 3)
	w, h = size or (1920, 1280)
	tod = tod if tod in SKIES else "Day"
	wall, accent = WALLS[seed % len(WALLS)], ACCENTS[seed % len(ACCENTS)]
	shade = 1.0 if tod == "Day" else 0.8 if tod == "Dusk" else 0.55
	wall = tuple(int(c * shade) for c in wall)
	img = Image.new("RGB", (w, h), wall)
	d = ImageDraw.Draw(img)
	floor_y = int(h * 0.68)
	wood = tuple(int(c * shade) for c in (172, 132, 94))
	d.rectangle([0, floor_y, w, h], fill=wood)
	for x in range(-w, w * 2, w // 14):  # floorboards in perspective
		d.line(
			[(w // 2 + (x - w // 2) // 3, floor_y), (x, h)], fill=tuple(int(c * 0.88) for c in wood), width=3
		)
	d.rectangle([0, floor_y - 10, w, floor_y], fill=tuple(int(c * 0.9) for c in wall))
	# window with sky
	wx = int(w * rnd.uniform(0.08, 0.5))
	ww, wh = int(w * rnd.uniform(0.3, 0.42)), int(h * 0.46)
	wy = int(h * 0.1)
	top, _mid, low = SKIES[tod]
	for y in range(wh):
		t = y / wh
		c = tuple(int(top[k] + (low[k] - top[k]) * t) for k in range(3))
		d.line([(wx, wy + y), (wx + ww, wy + y)], fill=c)
	for i in range(1, 3):
		d.line([(wx + ww * i // 3, wy), (wx + ww * i // 3, wy + wh)], fill=(40, 38, 36), width=8)
	d.rectangle([wx, wy, wx + ww, wy + wh], outline=(40, 38, 36), width=10)
	# curtain
	d.rectangle(
		[wx + ww + 10, wy - 20, wx + ww + 10 + w // 22, floor_y - 10],
		fill=tuple(int(c * 0.9) for c in accent),
	)
	fx = int(w * rnd.uniform(0.38, 0.52))  # furniture anchor
	dark = (52, 48, 46)
	if label == "Bedroom":
		d.rounded_rectangle(
			[fx, floor_y - h // 4, fx + w // 3, floor_y - h // 12], 30, fill=accent
		)  # headboard
		d.rounded_rectangle(
			[fx - 20, floor_y - h // 8, fx + w // 3 + 20, floor_y + h // 9], 26, fill=(245, 242, 236)
		)
		d.rounded_rectangle(
			[fx - 20, floor_y + h // 30, fx + w // 3 + 20, floor_y + h // 9],
			20,
			fill=tuple(int(c * 0.85) for c in accent),
		)
		for px in (fx + 40, fx + w // 6 + 20):
			d.rounded_rectangle(
				[px, floor_y - h // 9, px + w // 9, floor_y - h // 26], 22, fill=(255, 255, 255)
			)
		d.rectangle(
			[fx + w // 3 + 50, floor_y - h // 14, fx + w // 3 + 50 + w // 14, floor_y + h // 14], fill=dark
		)
	elif label in ("Kitchen", "Dining"):
		d.rectangle(
			[0, floor_y - h // 5, w, floor_y], fill=tuple(int(c * 0.72) for c in wall)
		)  # base cabinets
		d.rectangle([0, floor_y - h // 5 - 14, w, floor_y - h // 5], fill=dark)
		for x in range(40, w, w // 9):
			d.line([(x, floor_y - h // 5 + 10), (x, floor_y - 10)], fill=dark, width=3)
		d.rounded_rectangle(
			[fx - w // 8, floor_y + h // 30, fx + w // 4, floor_y + h // 5], 14, fill=(250, 248, 244)
		)  # island
		d.rectangle([fx - w // 8, floor_y + h // 30, fx + w // 4, floor_y + h // 30 + 16], fill=dark)
		for i in range(3):
			lx = fx - w // 12 + i * (w // 9)
			d.line([(lx, 0), (lx, h // 5)], fill=dark, width=4)
			d.ellipse([lx - 34, h // 5 - 10, lx + 34, h // 5 + 46], fill=accent)
	elif label == "Bathroom":
		d.rounded_rectangle(
			[fx, h // 6, fx + w // 5, h // 2], 40, fill=(200, 216, 224), outline=dark, width=6
		)  # mirror
		d.rectangle([fx - 40, floor_y - h // 6, fx + w // 5 + 40, floor_y], fill=dark)
		d.rounded_rectangle(
			[fx + 20, floor_y - h // 5, fx + w // 5 - 20, floor_y - h // 6 + 10], 16, fill=(255, 255, 255)
		)
		d.rounded_rectangle(
			[w // 12, floor_y - h // 12, w // 3, floor_y + h // 10],
			60,
			fill=(252, 252, 250),
			outline=(210, 205, 200),
			width=6,
		)
	else:  # Living / Lobby / Gym
		d.rounded_rectangle(
			[fx, floor_y - h // 6, fx + w // 3, floor_y + h // 22], 36, fill=accent
		)  # sofa back
		d.rounded_rectangle(
			[fx - 30, floor_y - h // 14, fx + w // 3 + 30, floor_y + h // 12],
			30,
			fill=tuple(min(255, int(c * 1.15)) for c in accent),
		)
		for i in range(3):
			cx = fx + 30 + i * (w // 10)
			d.rounded_rectangle(
				[cx, floor_y - h // 8, cx + w // 12, floor_y - h // 40], 22, fill=(246, 240, 230)
			)
		d.ellipse([fx - w // 5, floor_y + h // 9, fx + w // 8, floor_y + h // 5], fill=dark)  # coffee table
		lx = fx + w // 3 + w // 14
		d.line([(lx, floor_y + 20), (lx, h // 3)], fill=dark, width=8)  # floor lamp
		d.polygon(
			[(lx - 60, h // 3 + 70), (lx + 60, h // 3 + 70), (lx + 36, h // 3 - 20), (lx - 36, h // 3 - 20)],
			fill=(250, 226, 170),
		)
		d.rectangle(
			[w // 16, h // 5, w // 16 + w // 9, h // 5 + h // 5],
			outline=dark,
			width=8,
			fill=tuple(int(c * 0.8) for c in accent),
		)
	# plant
	px = int(w * 0.92)
	d.rectangle([px - 34, floor_y - 10, px + 34, floor_y + 80], fill=dark)
	for ang in range(200, 350, 22):
		ex, ey = (
			px + int(170 * math.cos(math.radians(ang))),
			floor_y - 10 + int(260 * math.sin(math.radians(ang))),
		)
		d.line([(px, floor_y - 10), (ex, ey)], fill=(47, 93, 67), width=16)
	try:
		font = ImageFont.load_default(size=max(14, w // 80))
	except TypeError:
		font = ImageFont.load_default()
	d.text((w - 24, h - 24), f"Demo image · {label}", fill=(255, 255, 255), font=font, anchor="rb")
	return img


def _interior_ideas(project, spec, start_seed):
	"""Three interior renders per home type, so every unit in the 3D explorer has interior ideas."""
	n = 0
	for pname, code, cat, *_rest in spec["products"]:
		if cat == "Plot":
			continue
		for room, tod in (("Living", "Day"), ("Bedroom", "Dusk"), ("Kitchen", "Day")):
			n += 1
			f = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"idea-{code.lower()}-{room.lower()}-{start_seed}.jpg",
					"content": _jpeg(_interior(start_seed + n, room, tod)),
					"is_private": 0,
				}
			)
			f.insert(ignore_permissions=True)
			item = frappe.get_doc(
				{
					"doctype": "Gallery Item",
					"title": f"{pname} — {room}",
					"project": project,
					"product": f"{project}-{code}",
					"media_type": "Render",
					"room_type": room,
					"time_of_day": tod,
					"file": f.file_url,
					"source": "Architect Render",
					"artists_impression": 1,
					"use_internal": 1,
					"use_website": 1,
					"use_social": 1,
				}
			)
			item.insert()
			item.reload()
			item.status = "Approved"
			item.save()


def reset_gallery():
	"""Delete demo gallery data and rebuild it (e.g. after changing the placeholder art)."""
	frappe.flags.process_media_now = True
	projects = [p["project_name"] for p in PROJECTS]
	items = frappe.get_all("Gallery Item", filters={"project": ["in", projects]}, pluck="name")
	for dt, field in (("Gallery Usage", "gallery_item"),):
		for name in frappe.get_all(dt, filters={field: ["in", items or [""]]}, pluck="name"):
			frappe.delete_doc(dt, name, force=True)
	for dt in ("Gallery Collection", "Shoot Request"):
		for name in frappe.get_all(dt, filters={"project": ["in", projects]}, pluck="name"):
			frappe.delete_doc(dt, name, force=True)
	for name in items:
		frappe.delete_doc("Gallery Item", name, force=True)
	random.seed(42)
	_gallery()
	frappe.db.commit()
	print(f"Rebuilt gallery ({len(items)} old items removed).")


def _jpeg(img):
	buf = io.BytesIO()
	img.save(buf, format="JPEG", quality=88)
	return buf.getvalue()
