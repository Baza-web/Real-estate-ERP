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
	("Swimming Pool", "Leisure", "🏊"),
	("Gym", "Fitness", "🏋️"),
	("Rooftop BBQ", "Leisure", "🍖"),
	("Kids' Play Area", "Kids", "🛝"),
	("24h Security", "Security", "🛡️"),
	("EV Charging", "Sustainability", "🔌"),
	("Clubhouse", "Community", "🏛️"),
	("Jogging Track", "Fitness", "🏃"),
	("Backup Generator", "Convenience", "⚡"),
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
		for dt in ("Gallery Collection", "Shoot Request", "Gallery Item", "Property Unit", "Project Product"):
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


def _unit(code, project, product, status, price, **extra):
	frappe.get_doc(
		{
			"doctype": "Property Unit",
			"unit_code": code,
			"project": project,
			"product": product,
			"status": status,
			"list_price": price,
			"currency": "LKR",
			**extra,
		}
	).insert()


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


def _placeholder(seed, project, label, tod, size=None, recompress=False):
	rnd = random.Random(seed)
	w, h = size or (1920, 1280)
	dark, light = PALETTES[seed % len(PALETTES)]
	if tod == "Night":
		dark, light = (12, 18, 40), (255, 210, 120)
	img = Image.new("RGB", (w, h), dark)
	d = ImageDraw.Draw(img)
	for y in range(h):  # sky gradient
		t = y / h
		d.line([(0, y), (w, y)], fill=tuple(int(dark[k] * (1 - t) + light[k] * t * 0.6) for k in range(3)))
	# buildings / shapes give the smart-crop something to find (off-centre on purpose)
	cx = int(w * rnd.uniform(0.25, 0.75))
	for _ in range(rnd.randint(3, 6)):
		bw, bh = rnd.randint(w // 12, w // 6), rnd.randint(h // 4, int(h * 0.7))
		x = cx + rnd.randint(-w // 4, w // 4) - bw // 2
		d.rectangle(
			[x, h - bh, x + bw, h], fill=tuple(min(255, c + 25) for c in dark), outline=light, width=3
		)
		for wy in range(h - bh + 20, h - 20, 40):
			for wx in range(x + 12, x + bw - 12, 30):
				if rnd.random() > 0.35:
					d.rectangle([wx, wy, wx + 14, wy + 20], fill=light)
	try:
		font = ImageFont.load_default(size=max(24, w // 30))
	except TypeError:
		font = ImageFont.load_default()
	d.text((40, 40), f"{project}\n{label} · {tod}".strip(" ·"), fill=(255, 255, 255), font=font)
	d.text((40, h - 70), "DEMO PLACEHOLDER", fill=(255, 255, 255), font=font)
	if recompress:  # same picture, re-saved smaller: should be caught as a duplicate
		img = img.resize((w // 2, h // 2))
	return img


def _jpeg(img):
	buf = io.BytesIO()
	img.save(buf, format="JPEG", quality=88)
	return buf.getvalue()
