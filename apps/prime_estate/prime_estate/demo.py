"""Phase 0 demo data. Run with: bench execute prime_estate.demo.setup

Loads 3 development projects (apartment / land / housing), a handful of Project
Products each, Property Units to drive the live price/stock rollups, an Amenity
master list, and ~60 Gallery Items with varied tags, rights, consent and approval
states — including some deliberately unapproved/expired/no-consent ones, so the
media picker's filtering is visibly exercised, not just unit-tested.

Demo project names are generic placeholders, not the real developer's trademarked
project names — this data is for exercising the app, not for the real catalogue.
"""

import io
import random

import frappe
from PIL import Image

AMENITIES = [
	("Swimming Pool", "pool"),
	("Fully Equipped Gym", "gym"),
	("Rooftop BBQ Deck", "bbq"),
	("Kids' Play Area", "playground"),
	("24-Hour Security", "security"),
	("EV Charging Bays", "ev"),
	("Function Hall", "hall"),
	("Landscaped Gardens", "garden"),
]

PLACEHOLDER_COLORS = [
	(214, 69, 65), (69, 123, 157), (87, 148, 97), (233, 196, 106),
	(38, 70, 83), (244, 162, 97), (142, 202, 230), (111, 92, 138),
]


def setup():
	company = _ensure_company()
	amenities = _ensure_amenities()

	projects = [
		_make_project(
			company,
			name="Riverside Towers",
			project_type="Apartment",
			city="Rajagiriya",
			products=[
				("Studio", "STU", "Apartment", (18_000_000, 22_000_000), 10),
				("1 Bedroom", "1BR", "Apartment", (26_000_000, 30_000_000), 16),
				("2 Bedroom", "2BR", "Apartment", (38_000_000, 45_000_000), 20),
				("3 Bedroom", "3BR", "Apartment", (55_000_000, 65_000_000), 8),
				("Penthouse", "PEN", "Apartment", (95_000_000, 120_000_000), 2),
			],
			amenities=amenities,
		),
		_make_project(
			company,
			name="Greenfield Plots",
			project_type="Land",
			city="Gampaha",
			products=[
				("Plot 8 Perch", "P08", "Plot", (6_500_000, 7_500_000), 14),
				("Plot 10 Perch", "P10", "Plot", (8_000_000, 9_200_000), 18),
				("Plot 15 Perch", "P15", "Plot", (11_500_000, 13_000_000), 10),
			],
			amenities=amenities[:3],
		),
		_make_project(
			company,
			name="Cedar Heights",
			project_type="Housing",
			city="Kottawa",
			products=[
				("House Type A", "HTA", "House", (28_000_000, 32_000_000), 12),
				("House Type B", "HTB", "House", (34_000_000, 39_000_000), 8),
			],
			amenities=amenities[2:6],
		),
	]

	_make_gallery_items(projects, amenities, total=60)
	frappe.db.commit()
	return {"projects": [p.name for p in projects]}


def _ensure_company():
	company_name = "Demo Prime Estate Co"
	if frappe.db.exists("Company", company_name):
		return company_name
	frappe.get_doc(
		{"doctype": "Company", "company_name": company_name, "default_currency": "LKR"}
	).insert(ignore_permissions=True)
	return company_name


def _ensure_amenities():
	docs = []
	for amenity_name, icon in AMENITIES:
		if not frappe.db.exists("Amenity", amenity_name):
			docs.append(
				frappe.get_doc(
					{"doctype": "Amenity", "amenity_name": amenity_name, "icon": icon}
				).insert(ignore_permissions=True)
			)
		else:
			docs.append(frappe.get_doc("Amenity", amenity_name))
	return docs


def _make_project(company, name, project_type, city, products, amenities):
	if frappe.db.exists("Development Project", frappe.scrub(name).replace("_", "-")):
		return frappe.get_doc(
			"Development Project", frappe.scrub(name).replace("_", "-")
		)

	project = frappe.get_doc(
		{
			"doctype": "Development Project",
			"project_name": name,
			"company": company,
			"project_type": project_type,
			"status": "Under Construction",
			"city": city,
			"tagline": f"{name} — demo data, placeholder content only",
			"short_description": f"A demo {project_type.lower()} project in {city} for Phase 0 testing.",
			"published": 1,
			"foreign_buyer_eligible": 1,
			"amenities": [{"amenity": a.name} for a in amenities],
			"selling_points": [
				{"selling_point": "Demo data — not a real listing"},
				{"selling_point": f"Close to {city} town centre"},
			],
		}
	).insert(ignore_permissions=True)

	for product_name, code, category, price_range, unit_count in products:
		_make_product_with_units(project, product_name, code, category, price_range, unit_count)

	return project


def _make_product_with_units(project, product_name, code, category, price_range, unit_count):
	product = frappe.get_doc(
		{
			"doctype": "Project Product",
			"project": project.name,
			"product_name": product_name,
			"product_code": code,
			"category": category,
			"marketing_description": f"{product_name} at {project.project_name} — demo listing.",
		}
	).insert(ignore_permissions=True)

	low, high = price_range
	for i in range(unit_count):
		price = low + int((high - low) * (i / max(unit_count - 1, 1)))
		status = "Available" if i < unit_count - max(1, unit_count // 4) else random.choice(
			["Booked", "Reserved", "Held"]
		)
		frappe.get_doc(
			{
				"doctype": "Property Unit",
				"project": project.name,
				"project_product": product.name,
				"unit_code": f"{code}-{i + 1:02d}-{frappe.generate_hash(length=4)}",
				"status": status,
				"list_price": price,
			}
		).insert(ignore_permissions=True)

	return product


def _placeholder_image_bytes(color):
	buffer = io.BytesIO()
	Image.new("RGB", (1920, 1280), color=color).save(buffer, format="JPEG", quality=85)
	return buffer.getvalue()


def _make_gallery_items(projects, amenities, total):
	media_types = ["Photo", "Render", "Drone Shot", "Amenity", "Lifestyle", "Location"]
	room_types = ["Living", "Kitchen", "Bedroom", "Bathroom", "Balcony"]
	sources = ["Architect Render", "Own Photographer", "Drone Vendor", "Site Engineer"]

	customer = None
	if not frappe.db.exists("Customer", "Demo Consented Buyer"):
		customer = frappe.get_doc(
			{"doctype": "Customer", "customer_name": "Demo Consented Buyer"}
		).insert(ignore_permissions=True)
	else:
		customer = frappe.get_doc("Customer", "Demo Consented Buyer")

	created = 0
	i = 0
	while created < total:
		project = projects[i % len(projects)]
		color = PLACEHOLDER_COLORS[i % len(PLACEHOLDER_COLORS)]
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"demo-gallery-{i}.jpg",
				"content": _placeholder_image_bytes(color),
				"is_private": 0,
			}
		).insert(ignore_permissions=True)

		# Deliberately mix in items that the media picker must filter out, so
		# `get_eligible_media` has something real to exclude in a demo, not just in tests.
		bucket = i % 8
		values = {
			"doctype": "Gallery Item",
			"project": project.name,
			"image": file_doc.file_url,
			"media_type": media_types[i % len(media_types)],
			"source": sources[i % len(sources)],
			"title": f"{project.project_name} — demo media {i + 1}",
			"room_type": room_types[i % len(room_types)] if bucket % 3 == 0 else None,
			"amenity": amenities[i % len(amenities)].name if bucket % 4 == 0 else None,
			"is_hero": 1 if bucket == 0 else 0,
			"sort_order": i,
		}

		if bucket == 1:
			values["status"] = "Uploaded"  # not yet approved
			values["rights_website"] = 1
		elif bucket == 2:
			values["status"] = "Approved for use"
			values["rights_website"] = 1
			values["rights_expiry"] = "2020-01-01"  # expired
		elif bucket == 3:
			values["status"] = "Approved for use"
			values["rights_social"] = 1  # approved, but not for Website
		elif bucket == 4:
			values["status"] = "Approved for use"
			values["rights_website"] = 1
			values["people_present"] = 1  # no consent reference -> picker must hide
		elif bucket == 5:
			values["status"] = "Approved for use"
			values["rights_website"] = 1
			values["rights_social"] = 1
			values["people_present"] = 1
			values["consent_reference"] = customer.name
		elif bucket == 6:
			values["status"] = "Approved for use"
			values["rights_website"] = 1
			values["is_artists_impression"] = 1
		else:
			values["status"] = "Approved for use"
			values["rights_website"] = 1
			values["rights_internal"] = 1

		frappe.get_doc(values).insert(ignore_permissions=True)
		created += 1
		i += 1
