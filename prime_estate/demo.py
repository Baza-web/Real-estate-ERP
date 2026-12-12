"""Phase 0 + Phase 1 demo data.

Run with:
    bench --site <site> execute prime_estate.demo.setup

Creates 3 projects (apartment, land, housing), their products (Studio, 1BR,
2BR, Penthouse, 8/10/15-perch plots, House Type A/B), ~60 placeholder gallery
items with tags/rights/consent variety, and one user per the roles this
phase actually needs (System Manager for the admin). Later phases add the
rest of the role list from Section 8 of the build prompt as their DocTypes
land -- there is no Sales Agent/Customer role yet because nothing in Phase 0
depends on them.

Phase 1 additions: real Building/Floor records for YOLO Residencies' two
towers (new units are linked to these directly -- building_label/floor_no
are populated from them by Property Unit.validate(), not the other way
round); one dated LK Tax Setting/LK Payroll Setting/Foreign Ownership
Rule/FX Rate Source record each; company_type on the demo company.

All media is a 1x1 placeholder JPEG attached as a real File (so the crop/
EXIF/perceptual-hash pipeline in services/media.py actually runs on it) --
there are no real project photos yet (see docs/PHASE0_PLAN.md).
"""

import io
import json
import random

import frappe
from frappe.utils import add_months, add_to_date, flt, getdate, now_datetime, today
from frappe.utils.file_manager import save_file
from PIL import Image

from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import (
	booking,
	commission,
	construction,
	invoicing,
	portal,
	pricing,
	reminders,
	revenue,
	revenue_run,
	sales_access,
	unit_qr,
	unit_status,
)

COMPANY = "Prime Estate Demo Pvt Ltd"

AMENITIES = [
	("Swimming Pool", "Leisure"),
	("Rooftop BBQ Deck", "Leisure"),
	("Fully Equipped Gymnasium", "Wellness"),
	("Children's Play Area", "Family"),
	("24-Hour Security", "Security"),
	("CCTV Surveillance", "Security"),
	("EV Charging Bays", "Technology"),
	("Landscaped Gardens", "Green"),
	("Visitor Parking", "Parking"),
	("High-Speed Fibre Ready", "Technology"),
]

GALLERY_SOURCES = ["Architect Render", "Own Photographer", "Site Engineer", "Drone Vendor", "Customer"]
MEDIA_TYPES = ["Photo", "Render", "Drone", "Site Progress", "Amenity", "Location", "Lifestyle"]
ROOM_TYPES = ["Living", "Kitchen", "Bedroom", "Bathroom", "Balcony"]
TIMES_OF_DAY = ["Day", "Dusk", "Night"]


def setup():
	frappe.flags.in_test = frappe.flags.in_test or False
	_ensure_company()
	_ensure_sri_lanka_config()
	amenities = _ensure_amenities()

	apartment = _create_apartment_project()
	land = _create_land_project()
	housing = _create_housing_project()

	for project in (apartment, land, housing):
		_attach_amenities(project, amenities)

	_create_apartment_products_and_units(apartment)
	_create_land_products_and_units(land)
	_create_housing_products_and_units(housing)

	_create_pricing_demo_data(apartment)
	_create_buyer_portal_demo_data(apartment)
	_create_sales_pipeline_demo_data(apartment)
	_create_lead_source_demo_data()
	_create_invoicing_demo_data()
	_create_sales_access_demo_data(apartment, housing)
	_create_people_demo_data(apartment, land, housing)
	_create_construction_demo_data(apartment)
	_create_procurement_demo_data(apartment)
	_create_revenue_run_demo_data(apartment)
	_create_commission_demo_data()
	_create_sales_kpis_demo_data(housing)
	_create_cancellation_demo_data(apartment)
	_create_unit_transfer_demo_data(apartment)
	reminders.send_due_reminders()

	for project in (apartment, land, housing):
		_create_gallery_items(project)

	_create_unit_media_demo_data(apartment)
	_create_unit_qr_demo_data(apartment)

	frappe.db.commit()
	print("Demo data ready. Projects:", apartment.name, land.name, housing.name)
	print("Visit /projects, /projects/<slug> and /explore/<slug> once the site is published.")


def _ensure_fixtures():
	# Bench install-app never runs ERPNext's Setup Wizard, so standard masters
	# (Warehouse Type, UOM, Territory, ...) that Company.create_default_warehouses()
	# and friends expect don't exist yet. install_fixtures() is the same seeding
	# the wizard would have done.
	if frappe.db.exists("Warehouse Type", "Transit"):
		return
	from erpnext.setup.setup_wizard.operations.install_fixtures import install as install_fixtures

	install_fixtures(country="Sri Lanka")


def _ensure_fiscal_year():
	# Bench install-app never runs the Setup Wizard, so no Fiscal Year exists
	# at all -- and every Sales Order/Invoice validates its date falls inside
	# one. One global (no Companies restriction) calendar-year Fiscal Year
	# covering today is enough for demo data.
	year = getdate().year
	name = str(year)
	if frappe.db.exists("Fiscal Year", name):
		return
	frappe.get_doc(
		{
			"doctype": "Fiscal Year",
			"year": name,
			"year_start_date": f"{year}-01-01",
			"year_end_date": f"{year}-12-31",
		}
	).insert(ignore_permissions=True)


def _ensure_price_list():
	# Same gap as the Fiscal Year above: Setup Wizard creates "Standard
	# Selling"/"Standard Buying", install_fixtures() doesn't.
	if frappe.db.exists("Price List", "Standard Selling"):
		return
	frappe.get_doc(
		{
			"doctype": "Price List",
			"price_list_name": "Standard Selling",
			"currency": "LKR",
			"selling": 1,
			"enabled": 1,
		}
	).insert(ignore_permissions=True)


def _ensure_company():
	_ensure_fixtures()
	_ensure_fiscal_year()
	_ensure_price_list()
	if frappe.db.exists("Company", COMPANY):
		# "Developer accounts" (Section 2): this demo company runs an
		# apartment tower, a land subdivision and a housing scheme under one
		# entity, so "Mixed" is the honest company_type. Set even when the
		# company already existed from an earlier (Phase 0) run.
		frappe.db.set_value(
			"Company",
			COMPANY,
			{
				"company_type": "Mixed",
				# Phase 9c: services.portal._support_contact() surfaces these
				# standard ERPNext fields on the buyer portal -- a real
				# in-app path to reach someone, not a fabricated number.
				"phone_no": "+94 11 234 5678",
				"email": "support@realityflow.demo",
			},
		)
		return
	company = frappe.new_doc("Company")
	company.company_name = COMPANY
	company.default_currency = "LKR"
	company.country = "Sri Lanka"
	company.company_type = "Mixed"
	company.phone_no = "+94 11 234 5678"
	company.email = "support@realityflow.demo"
	company.insert(ignore_permissions=True)


def _ensure_sri_lanka_config():
	"""Phase 1's dated Sri Lanka config (Section 3, "Sri Lanka regional"),
	read everywhere through sri_lanka/rates.py -- never hard-coded. These are
	placeholder figures for demo purposes only; see docs/PHASE1_PLAN.md for
	exactly which of these are flagged as unverified against a real source.
	"""
	if not frappe.db.exists("LK Tax Setting", {"effective_from": "2024-01-01"}):
		tax_setting = frappe.new_doc("LK Tax Setting")
		tax_setting.effective_from = "2024-01-01"
		tax_setting.vat_rate = 18
		tax_setting.vat_registration_threshold = 80_000_000
		tax_setting.sscl_rate = 2.5
		tax_setting.sscl_threshold = 120_000_000
		tax_setting.wht_rate = 10
		for slab_from, slab_to, rate_percent in (
			(0, 5_000_000, 0),
			(5_000_000, None, 4),
		):
			tax_setting.append(
				"stamp_duty_slabs",
				{"slab_from": slab_from, "slab_to": slab_to, "rate_percent": rate_percent},
			)
		tax_setting.insert(ignore_permissions=True)

	if not frappe.db.exists("LK Payroll Setting", {"effective_from": "2024-01-01"}):
		payroll_setting = frappe.new_doc("LK Payroll Setting")
		payroll_setting.effective_from = "2024-01-01"
		payroll_setting.epf_employee_percent = 8
		payroll_setting.epf_employer_percent = 12
		payroll_setting.etf_percent = 3
		for bracket_from, bracket_to, rate_percent in (
			(0, 150_000, 0),
			(150_000, 233_333, 6),
			(233_333, None, 18),
		):
			payroll_setting.append(
				"apit_brackets",
				{"bracket_from": bracket_from, "bracket_to": bracket_to, "rate_percent": rate_percent},
			)
		payroll_setting.insert(ignore_permissions=True)

	if not frappe.db.exists("Foreign Ownership Rule", {"effective_from": "2024-01-01"}):
		frappe.get_doc(
			{
				"doctype": "Foreign Ownership Rule",
				"effective_from": "2024-01-01",
				"block_freehold_land_to_foreigners": 1,
				"require_remittance_proof_for_condos": 1,
				"notes": "Demo placeholder -- confirm against current BOI/Land (Restrictions on Alienation) Act guidance.",
			}
		).insert(ignore_permissions=True)

	if not frappe.db.exists("FX Rate Source", {"currency": "USD", "effective_from": "2024-01-01"}):
		frappe.get_doc(
			{
				"doctype": "FX Rate Source",
				"currency": "USD",
				"rate": 300.0,
				"effective_from": "2024-01-01",
				"source": "Manual",
			}
		).insert(ignore_permissions=True)


def _ensure_amenities():
	docs = []
	for name, category in AMENITIES:
		if frappe.db.exists("Amenity", name):
			docs.append(frappe.get_doc("Amenity", name))
			continue
		doc = frappe.new_doc("Amenity")
		doc.amenity_name = name
		doc.category = category
		doc.insert(ignore_permissions=True)
		docs.append(doc)
	return docs


def _attach_amenities(project, amenities, count=5):
	# _new_project() is idempotent (returns the existing doc on a re-run), but this
	# wasn't -- every re-run of setup() kept appending another `count` amenities to
	# an already-populated project, so a project's amenities child table grew without
	# bound across repeated `bench execute prime_estate.demo.setup` runs. Guard it the
	# same way: a project that already has amenities attached is left alone.
	if project.amenities:
		return
	chosen = random.sample(amenities, min(count, len(amenities)))
	for amenity in chosen:
		project.append("amenities", {"amenity": amenity.name})
	project.save(ignore_permissions=True)


def _geolocation(lat, lon):
	"""A minimal GeoJSON Point, the shape Frappe's Geolocation fieldtype stores -- used here
	so demo projects have a real map_location for services.sunlight.estimate_sun_exposure().
	"""
	return json.dumps(
		{
			"type": "FeatureCollection",
			"features": [
				{"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [lon, lat]}}
			],
		}
	)


def _new_project(slug, **kwargs):
	if frappe.db.exists("Development Project", slug):
		return frappe.get_doc("Development Project", slug)
	doc = frappe.new_doc("Development Project")
	doc.slug = slug
	doc.company = COMPANY
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _create_apartment_project():
	return _new_project(
		"yolo-residencies",
		project_name="YOLO Residencies",
		project_type="Apartment",
		status="Under Construction",
		tagline="Life, elevated. Two towers above Colombo.",
		short_description="A two-tower condominium development in Rajagiriya with Studio, 1BR, 2BR and Penthouse units.",
		description_en="<p>YOLO Residencies brings resort-style amenities to everyday living, minutes from central Colombo.</p>",
		city="Rajagiriya",
		district="Colombo",
		map_location=_geolocation(6.9068, 79.8970),
		why_location="Ten minutes from the Colombo city centre with direct highway access.",
		land_extent_perches=120,
		total_buildings=2,
		developer="Prime Estate Developments",
		architect="Studio Placeholder Architects",
		contractor="Placeholder Construction Co.",
		published=1,
		explorer_enabled=1,
		foreign_buyer_eligible=1,
		launch_date="2025-01-15",
		expected_completion="2027-12-31",
	)


def _create_land_project():
	return _new_project(
		"green-fields-gampaha",
		project_name="Green Fields Gampaha",
		project_type="Land",
		status="Launched",
		tagline="Your own ground, close to everything.",
		short_description="Freehold residential plots of 8, 10 and 15 perches in a gated layout near Gampaha.",
		description_en="<p>A fully-fenced plot development with internal roads, drainage and electricity already in.</p>",
		city="Gampaha",
		district="Gampaha",
		map_location=_geolocation(7.0917, 79.9999),
		why_location="Close to the Colombo-Kandy highway and the Gampaha town centre.",
		land_extent_perches=600,
		total_buildings=0,
		developer="Prime Estate Developments",
		published=1,
		explorer_enabled=1,
		foreign_buyer_eligible=0,
		foreign_buyer_notes="Freehold land sale to foreign nationals is restricted under current Sri Lankan law.",
		launch_date="2024-06-01",
		expected_completion="2025-06-01",
	)


def _create_housing_project():
	return _new_project(
		"palm-grove-houses",
		project_name="Palm Grove Houses",
		project_type="Housing",
		status="Launched",
		tagline="Twenty houses, two designs, one community.",
		short_description="A gated housing development of 20 houses in two layouts, near Kurunegala.",
		description_en="<p>Palm Grove offers Type A and Type B houses on their own plots within a shared, secured layout.</p>",
		city="Kurunegala",
		district="Kurunegala",
		map_location=_geolocation(7.4867, 80.3647),
		land_extent_perches=400,
		total_buildings=20,
		developer="Prime Estate Developments",
		published=1,
		explorer_enabled=1,
		foreign_buyer_eligible=1,
		launch_date="2024-09-01",
		expected_completion="2026-03-01",
	)


def _new_product(code, **kwargs):
	if frappe.db.exists("Project Product", code):
		return frappe.get_doc("Project Product", code)
	doc = frappe.new_doc("Project Product")
	doc.product_code = code
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _ensure_building(project, building_name, **kwargs):
	name = frappe.db.get_value("Building", {"project": project, "building_name": building_name})
	if name:
		return frappe.get_doc("Building", name)
	doc = frappe.new_doc("Building")
	doc.project = project
	doc.building_name = building_name
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _ensure_floor(building, floor_no, **kwargs):
	name = frappe.db.get_value("Floor", {"building": building, "floor_no": floor_no})
	if name:
		return frappe.get_doc("Floor", name)
	doc = frappe.new_doc("Floor")
	doc.building = building
	doc.floor_no = floor_no
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _new_unit(unit_code, **kwargs):
	if frappe.db.exists("Property Unit", unit_code):
		return frappe.get_doc("Property Unit", unit_code)
	doc = frappe.new_doc("Property Unit")
	doc.unit_code = unit_code
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _create_apartment_products_and_units(project):
	products = [
		dict(
			code="YOLO-STUDIO",
			product_name="Studio",
			category="Apartment",
			bedrooms=0,
			bathrooms=1,
			area_carpet_min=380,
			area_carpet_max=420,
			floors=15,
			buildings=["Tower A", "Tower B"],
			units_per_floor=2,
			price=18500000,
		),
		dict(
			code="YOLO-1BR",
			product_name="1 Bedroom",
			category="Apartment",
			bedrooms=1,
			bathrooms=1,
			area_carpet_min=550,
			area_carpet_max=600,
			floors=15,
			buildings=["Tower A", "Tower B"],
			units_per_floor=3,
			price=26500000,
		),
		dict(
			code="YOLO-2BR",
			product_name="2 Bedroom",
			category="Apartment",
			bedrooms=2,
			bathrooms=2,
			area_carpet_min=850,
			area_carpet_max=920,
			floors=15,
			buildings=["Tower A", "Tower B"],
			units_per_floor=2,
			price=38500000,
		),
		dict(
			code="YOLO-PH",
			product_name="Penthouse",
			category="Apartment",
			bedrooms=3,
			bathrooms=3,
			area_carpet_min=1800,
			area_carpet_max=1800,
			floors=1,
			buildings=["Tower A", "Tower B"],
			units_per_floor=1,
			price=95000000,
		),
	]

	for p in products:
		product = _new_product(
			p["code"],
			project=project.name,
			product_name=p["product_name"],
			category=p["category"],
			bedrooms=p["bedrooms"],
			bathrooms=p["bathrooms"],
			balconies=1,
			parking_slots=1 if p["bedrooms"] else 0,
			area_carpet_min=p["area_carpet_min"],
			area_carpet_max=p["area_carpet_max"],
		)
		for building in p["buildings"]:
			building_doc = _ensure_building(project.name, building, building_type="Tower", total_floors=15)
			start_floor = p["floors"] if p["code"] == "YOLO-PH" else 1
			for floor_no in range(start_floor, start_floor + p["floors"]):
				floor_doc = _ensure_floor(building_doc.name, floor_no)
				for seq in range(1, p["units_per_floor"] + 1):
					unit_code = f"{project.name}-{building.replace(' ', '')}-{floor_no:02d}-{seq}-{p['code']}"
					status = (
						"Available"
						if random.random() > 0.3
						else random.choice(["Booked", "Agreement Signed", "Reserved", "Held"])
					)
					_new_unit(
						unit_code,
						project=project.name,
						project_product=product.name,
						building=building_doc.name,
						floor=floor_doc.name,
						status=status,
						area_carpet=p["area_carpet_min"]
						+ random.randint(0, int(p["area_carpet_max"] - p["area_carpet_min"] or 1)),
						facing=random.choice(["North", "South", "East", "West", "North-East", "South-West"]),
						view_tags=random.choice(["city", "garden", "sea, city", "garden, pool"]),
						is_corner=1 if seq == 1 else 0,
						parking_slots=1 if p["bedrooms"] else 0,
						list_price=p["price"] + floor_no * 50000,
						mesh_name=f"{building.replace(' ', '')}_F{floor_no:02d}_U{seq:02d}",
					)
		product.reload()
		product.recompute_price()


def _create_pricing_demo_data(project):
	"""Phase 2a: an Active Unit Price List for YOLO Residencies, replacing
	the Phase 0 hand-typed unit prices (set directly in _new_unit() calls
	above) with ones services.pricing.compute_price() computes -- activating
	it recomputes every unit's list_price to match. Also one sample,
	within-threshold-discount Unit Price Quote.
	"""
	if frappe.get_all("Unit Price List", filters={"project": project.name}, limit=1):
		return

	rules = [
		dict(
			project_product="YOLO-STUDIO",
			rate_basis="Per Sq Ft",
			base_rate=45000,
			floor_rise_amount=50000,
			premium_sea=1500000,
			premium_lake=800000,
			premium_park=500000,
			premium_city=300000,
			corner_premium=750000,
			parking_slot_rate=500000,
			phase_escalation_after_percent_sold=30,
			phase_escalation_percent=5,
		),
		dict(
			project_product="YOLO-1BR",
			rate_basis="Per Sq Ft",
			base_rate=43000,
			floor_rise_amount=50000,
			premium_sea=1800000,
			premium_lake=900000,
			premium_park=600000,
			premium_city=350000,
			corner_premium=850000,
			parking_slot_rate=500000,
			phase_escalation_after_percent_sold=30,
			phase_escalation_percent=5,
		),
		dict(
			project_product="YOLO-2BR",
			rate_basis="Per Sq Ft",
			base_rate=42000,
			floor_rise_amount=50000,
			premium_sea=2200000,
			premium_lake=1100000,
			premium_park=700000,
			premium_city=400000,
			corner_premium=1000000,
			parking_slot_rate=500000,
			phase_escalation_after_percent_sold=30,
			phase_escalation_percent=5,
		),
		dict(
			project_product="YOLO-PH",
			rate_basis="Per Sq Ft",
			base_rate=50000,
			floor_rise_amount=0,
			premium_sea=5000000,
			premium_lake=2500000,
			premium_park=1500000,
			premium_city=1000000,
			corner_premium=0,
			parking_slot_rate=500000,
			phase_escalation_after_percent_sold=30,
			phase_escalation_percent=5,
		),
	]

	price_list = frappe.get_doc(
		{
			"doctype": "Unit Price List",
			"project": project.name,
			"effective_from": getdate(),
			"rules": rules,
		}
	)
	price_list.insert(ignore_permissions=True)
	pricing.transition_list(price_list.name, "Pending Approval")
	pricing.transition_list(price_list.name, "Active")

	sample_unit = f"{project.name}-TowerA-02-1-YOLO-1BR"
	if frappe.db.exists("Property Unit", sample_unit) and not frappe.get_all(
		"Unit Price Quote", filters={"unit": sample_unit}, limit=1
	):
		quote = frappe.get_doc(
			{
				"doctype": "Unit Price Quote",
				"unit": sample_unit,
				"discount_amount": 500000,
				"discount_reason": "Early-bird launch offer",
				"valid_till": add_months(getdate(), 1),
			}
		)
		quote.insert(ignore_permissions=True)
		pricing.transition_quote(quote.name, "Approved")


def _create_buyer_portal_demo_data(project):
	"""docs/BUYER_PORTAL_PLAN.md: one buyer, with a submitted Sales Order and
	a down-payment-plus-instalments Payment Schedule against a real demo
	unit, and portal access already granted -- so /my-units has something
	to show without touching the desk first.
	"""
	unit_code = f"{project.name}-TowerA-01-1-YOLO-STUDIO"
	if not frappe.db.exists("Property Unit", unit_code):
		return

	unit = frappe.get_doc("Property Unit", unit_code)
	if unit.status != "Agreement Signed":
		frappe.db.set_value("Property Unit", unit.name, "status", "Agreement Signed")

	customer_name = "Demo Buyer - Nadeesha Perera"
	if frappe.db.exists("Customer", customer_name):
		customer = frappe.get_doc("Customer", customer_name)
	else:
		customer = frappe.new_doc("Customer")
		customer.customer_name = customer_name
		customer.customer_type = "Individual"
		customer.customer_group = "Individual"
		customer.territory = "Sri Lanka"
		customer.insert(ignore_permissions=True)

	existing_so = frappe.get_all(
		"Sales Order",
		filters={"property_unit": unit.name, "docstatus": ["!=", 2]},
		limit=1,
		pluck="name",
	)
	if existing_so:
		so = frappe.get_doc("Sales Order", existing_so[0])
	else:
		item_code = portal._get_or_create_item_for_product(unit.project_product)
		total = unit.list_price
		down_payment = round(total * 0.2, -3)
		remainder = total - down_payment
		instalment = round(remainder / 3, -3)
		last_instalment = remainder - instalment * 2
		transaction_date = getdate()

		so = frappe.new_doc("Sales Order")
		so.company = COMPANY
		so.customer = customer.name
		so.contact_email = "nadeesha.perera.demo@example.com"
		so.transaction_date = transaction_date
		so.delivery_date = add_months(transaction_date, 1)
		so.currency = "LKR"
		so.selling_price_list = "Standard Selling"
		so.price_list_currency = "LKR"
		so.plc_conversion_rate = 1
		so.property_unit = unit.name
		so.append("items", {"item_code": item_code, "qty": 1, "rate": total})
		# ERPNext's own accounts_controller.update_payment_schedule() always
		# overwrites a row's stored payment_amount from
		# `grand_total * invoice_portion / 100` once invoice_portion is set
		# (accounts_controller.py's update_payment_schedule(), not something
		# this app controls) -- so an independently-rounded invoice_portion
		# per row (round(amount / total * 100, 2)) can silently drift the
		# *stored* amounts away from the amount/last_instalment split above.
		# Three equal instalments round to the same percentage and overshoot
		# 100% by a cent-scale fraction that, multiplied back by a multi-
		# million-rupee grand_total, blows well past
		# validate_payment_schedule_amount()'s 0.1 tolerance. Only the last
		# row's portion is the exact remainder to 100.00 (mirroring how
		# last_instalment above is already an exact remainder, not an
		# independently-rounded third), so the four rows' overwritten
		# amounts always reconcile to the cent.
		down_portion = round(down_payment / total * 100, 2)
		instalment_portion = round(instalment / total * 100, 2)
		last_portion = round(100 - down_portion - instalment_portion * 2, 2)
		for i, (due_date, amount, paid, portion) in enumerate(
			(
				(transaction_date, down_payment, down_payment, down_portion),
				(add_months(transaction_date, 1), instalment, 0, instalment_portion),
				(add_months(transaction_date, 2), instalment, 0, instalment_portion),
				(add_months(transaction_date, 3), last_instalment, 0, last_portion),
			)
		):
			so.append(
				"payment_schedule",
				{
					"due_date": due_date,
					"description": "Down Payment" if i == 0 else f"Instalment {i}",
					"invoice_portion": portion,
					"payment_amount": amount,
					"base_payment_amount": amount,
					"paid_amount": paid,
					"outstanding": amount - paid,
				},
			)
		so.insert(ignore_permissions=True)
		so.submit()

		# Phase 9c: backdate "Instalment 1" into the past via a direct SQL
		# write, not a resubmit -- ERPNext's own validate_payment_schedule_dates()
		# rejects a schedule row dated before the order's posting date, and
		# re-running validate() against a repriced/re-dated order risks the
		# "Total Payment Amount ... must equal Grand/Rounded Total" check
		# tripping on a price list rate resolved for a different date. This
		# way the portal's new overdue-row styling has something real to show
		# on every demo load, not just whenever the calendar happens to catch
		# up to a future due date.
		first_instalment = frappe.get_all(
			"Payment Schedule",
			filters={"parent": so.name, "parenttype": "Sales Order", "description": "Instalment 1"},
			pluck="name",
		)
		if first_instalment:
			frappe.db.set_value(
				"Payment Schedule", first_instalment[0], "due_date", add_months(transaction_date, -1)
			)

	portal.grant_portal_access(so.name)


def _create_sales_pipeline_demo_data(project):
	"""Phase 2b's sales pipeline scaffolding: Channel Partner, Payment Plan
	Template, Site Visit, Unit Booking. Runs against the apartment project's
	own demo units -- a fresh Available one for each booking, left alone by
	_create_buyer_portal_demo_data's unit/customer above.
	"""
	agent = _ensure_channel_partner(
		"Shanika Fernando",
		partner_type="Individual Agent",
		phone="+94 77 222 3344",
		email="shanika.agent.demo@example.com",
		commission_type="Percentage",
		commission_rate=1.5,
	)
	agency = _ensure_channel_partner(
		"Horizon Realty Partners",
		partner_type="Agency",
		agency_name="Horizon Realty Partners (Pvt) Ltd",
		phone="+94 11 234 5678",
		email="info.horizon.demo@example.com",
		commission_type="Percentage",
		commission_rate=2.0,
	)

	down_payment_plan = _ensure_generated_payment_plan(
		"Standard 20% Down, 24 Months",
		plan_type="Down-payment + Monthly",
		down_payment_percent=20,
		tenure_months=24,
		description="20% on signing, the balance spread evenly over 24 months.",
	)
	interest_free_plan = _ensure_generated_payment_plan(
		"1% Monthly Interest-free (36mo)",
		plan_type="1% Monthly Interest-free",
		down_payment_percent=10,
		tenure_months=36,
		description="10% on signing, 1% of the price every month for 36 months, balance on handover.",
	)
	_ensure_custom_payment_plan("Full Payment on Signing")

	visitor_name = "Demo Prospect - Ruwan Jayasuriya"
	if not frappe.db.exists("Site Visit", {"prospect_name": visitor_name, "project": project.name}):
		frappe.get_doc(
			{
				"doctype": "Site Visit",
				"prospect_name": visitor_name,
				"phone": "+94 71 555 1122",
				"email": "ruwan.prospect.demo@example.com",
				"project": project.name,
				"channel_partner": agent.name,
				"scheduled_on": add_to_date(now_datetime(), days=-5),
				"status": "Completed",
				"interested_in_booking": 1,
				"feedback": "Liked the 2BR corner units on the upper floors. Asked for a payment plan comparison.",
			}
		).insert(ignore_permissions=True)

	units = frappe.get_all(
		"Property Unit",
		filters={"project": project.name, "status": "Available"},
		order_by="name",
		pluck="name",
		limit_page_length=2,
	)
	if len(units) >= 1:
		kasun_booking = _ensure_unit_booking(
			units[0],
			customer_name="Demo Buyer - Kasun Silva",
			channel_partner=agency.name,
			payment_plan_template=down_payment_plan.name,
			booking_fee_amount=500000,
			kyc=dict(
				full_name="Kasun Silva", nic_or_passport="912345678V", address="45 Galle Road, Colombo 03"
			),
			progress_to="Booked",
		)
		_ensure_sale_contract(kasun_booking, down_payment_plan.name, "kasun.silva.demo@example.com")
	if len(units) >= 2:
		_ensure_unit_booking(
			units[1],
			customer_name="Demo Buyer - Tharushi Wickramasinghe",
			channel_partner=agent.name,
			payment_plan_template=interest_free_plan.name,
			booking_fee_amount=350000,
			kyc=dict(
				full_name="Tharushi Wickramasinghe",
				nic_or_passport="965432109V",
				address="12 Flower Road, Colombo 07",
			),
			progress_to="KYC Pending",
		)


def _create_lead_source_demo_data():
	"""Phase 2f: a handful of Lead Source Mapping rows, and lead_source set
	on the Ruwan Jayasuriya Site Visit above so the "pick a source, Hosted
	By fills in" behaviour (public/js/site_visit.js) has a real mapping to
	show, not just an empty list. Idempotent -- safe to rerun demo.py.
	"""
	for source, notes in (
		("Facebook Ads", "Paid social campaigns for the apartment project."),
		("Property Portal", "ikman.lk / lamudi.lk listings."),
		("Walk-in", "Visited the site office without a prior enquiry."),
		("Referral", "Referred in by an existing buyer."),
		("Website", "Phase 9a: the public /projects/<slug> enquiry form (services/leads.py)."),
	):
		if frappe.db.exists("Lead Source Mapping", source):
			continue
		frappe.get_doc(
			{
				"doctype": "Lead Source Mapping",
				"lead_source": source,
				"default_agent": "Administrator",
				"notes": notes,
			}
		).insert(ignore_permissions=True)

	frappe.db.set_value(
		"Site Visit",
		{"prospect_name": "Demo Prospect - Ruwan Jayasuriya"},
		"lead_source",
		"Property Portal",
		update_modified=False,
	)


def _create_invoicing_demo_data():
	"""Phase 2d: exercises generate_due_invoices()/record_payment() against
	the Kasun Silva Sale Contract above -- its down-payment row is due on
	contract_date (today), so it's immediately eligible. Gives /my-units and
	/orders/<name> a real invoiced + partially-paid row to show, not just an
	un-invoiced schedule. Idempotent -- safe to rerun demo.py.
	"""
	invoicing.generate_due_invoices()

	contract_name = frappe.db.get_value(
		"Sale Contract", {"customer": "Demo Buyer - Kasun Silva", "docstatus": 1}, "name"
	)
	if not contract_name:
		return

	invoiced_rows = frappe.get_all(
		"Sale Contract Payment Schedule",
		filters={"parent": contract_name, "parenttype": "Sale Contract", "sales_invoice": ["is", "set"]},
		fields=["payment_amount", "paid_amount"],
	)
	if not invoiced_rows:
		return
	if any(flt(row.paid_amount) for row in invoiced_rows):
		return  # Already paid on an earlier run.

	down_payment = flt(invoiced_rows[0].payment_amount)
	invoicing.record_payment(contract_name, round(down_payment * 0.4, 2), mode_of_payment="Cash")


def _create_sales_access_demo_data(*projects):
	"""Phase 4a: one demo Sales Executive, scoped to the given projects only
	-- so logging in as this user shows Frappe's User Permission filtering
	actually narrowing the catalogue/pipeline doctypes, not just the role
	existing unused."""
	email = "sales.exec@realityflow.lk"
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Demo Sales Executive",
				"user_type": "System User",
				"send_welcome_email": 0,
				"roles": [{"role": "Sales Executive"}],
			}
		).insert(ignore_permissions=True)

	as_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		sales_access.grant(email, [p.name for p in projects])
	finally:
		frappe.set_user(as_user)


def _ensure_gender(gender_name):
	if frappe.db.exists("Gender", gender_name):
		return gender_name
	frappe.get_doc({"doctype": "Gender", "gender": gender_name}).insert(ignore_permissions=True)
	return gender_name


def _ensure_branch(branch_name):
	if frappe.db.exists("Branch", branch_name):
		return branch_name
	frappe.get_doc({"doctype": "Branch", "branch": branch_name}).insert(ignore_permissions=True)
	return branch_name


def _ensure_holiday_list_assignment(company):
	"""hrms resolves Leave Application ledger entries through a submitted
	Holiday List Assignment (company- or employee-level), not a plain field
	-- see hrms/utils/holiday_list.py:get_holiday_list_for_employee(). Demo
	data needs one company-level assignment so Leave Application.on_submit()
	doesn't throw "No Holiday List was found"."""
	year = getdate().year
	list_name = f"Demo Holiday List {year}"
	if not frappe.db.exists("Holiday List", list_name):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": list_name,
				"from_date": f"{year}-01-01",
				"to_date": f"{year}-12-31",
			}
		).insert(ignore_permissions=True)

	if frappe.db.exists(
		"Holiday List Assignment",
		{"assigned_to": company, "applicable_for": "Company", "docstatus": 1},
	):
		return
	frappe.get_doc(
		{
			"doctype": "Holiday List Assignment",
			"applicable_for": "Company",
			"assigned_to": company,
			"holiday_list": list_name,
			"from_date": f"{year}-01-01",
		}
	).insert(ignore_permissions=True).submit()


def _ensure_employee(
	first_name, last_name, *, branch, department, gender, date_of_birth, date_of_joining, user_id=None
):
	filters = (
		{"user_id": user_id}
		if user_id
		else {"first_name": first_name, "last_name": last_name, "company": COMPANY}
	)
	existing = frappe.db.get_value("Employee", filters, "name")
	if existing:
		return existing
	doc = frappe.get_doc(
		{
			"doctype": "Employee",
			"first_name": first_name,
			"last_name": last_name,
			"company": COMPANY,
			"branch": branch,
			"department": department,
			"gender": _ensure_gender(gender),
			"date_of_birth": date_of_birth,
			"date_of_joining": date_of_joining,
			"status": "Active",
			"user_id": user_id,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _create_people_demo_data(apartment, land, housing):
	"""Phase 7b: People is mostly hrms's own doctypes -- Employee/Branch/
	Department already exist once hrms is installed (Department even seeds
	one per company automatically), and Attendance/Leave Application need
	nothing from prime_estate -- see docs/PHASE7_PLAN.md. This only needs
	enough records that the new People workspace isn't empty, and so the
	existing demo Sales Executive user (sales.exec@realityflow.lk, Phase 4a)
	has a matching Employee record next to their Sales Target (Phase 6c).
	"""
	abbr = frappe.db.get_value("Company", COMPANY, "abbr")
	_ensure_holiday_list_assignment(COMPANY)
	for project in (apartment, land, housing):
		_ensure_branch(project.district)

	sales_exec = _ensure_employee(
		"Demo",
		"Sales Executive",
		branch=apartment.district,
		department=f"Sales - {abbr}",
		gender="Female",
		date_of_birth=add_months(getdate(), -12 * 29),
		date_of_joining=add_months(getdate(), -18),
		user_id="sales.exec@realityflow.lk",
	)

	site_engineer = _ensure_employee(
		"Ruwan",
		"Bandara",
		branch=apartment.district,
		department=f"Operations - {abbr}",
		gender="Male",
		date_of_birth=add_months(getdate(), -12 * 34),
		date_of_joining=add_months(getdate(), -30),
	)

	if not frappe.db.exists("Attendance", {"employee": site_engineer}):
		for days_ago, status in ((0, "Present"), (1, "Present"), (2, "On Leave")):
			frappe.get_doc(
				{
					"doctype": "Attendance",
					"employee": site_engineer,
					"company": COMPANY,
					"attendance_date": add_to_date(getdate(), days=-days_ago),
					"status": status,
				}
			).insert(ignore_permissions=True).submit()

	year = getdate().year
	if not frappe.db.exists("Leave Allocation", {"employee": sales_exec, "leave_type": "Casual Leave"}):
		frappe.get_doc(
			{
				"doctype": "Leave Allocation",
				"employee": sales_exec,
				"company": COMPANY,
				"leave_type": "Casual Leave",
				"from_date": f"{year}-01-01",
				"to_date": f"{year}-12-31",
				"new_leaves_allocated": 14,
			}
		).insert(ignore_permissions=True).submit()

	if not frappe.db.exists("Leave Application", {"employee": sales_exec}):
		frappe.get_doc(
			{
				"doctype": "Leave Application",
				"employee": sales_exec,
				"company": COMPANY,
				"leave_type": "Casual Leave",
				"posting_date": getdate(),
				"from_date": add_to_date(getdate(), days=3),
				"to_date": add_to_date(getdate(), days=4),
				"status": "Approved",
			}
		).insert(ignore_permissions=True).submit()


def _create_revenue_run_demo_data(apartment):
	"""Phase 5f: exercises services/revenue_run.py end-to-end against YOLO
	Residencies' Tower A -- a Project Cost Estimate, four more sold Tower A
	units mixing Over Time/Point in Time and invoiced/not-yet-invoiced
	schedule rows (so the Phase 5e reports show a real Contract Asset *and* a
	real Contract Liability, not just one), and one generated-and-submitted
	demo Revenue Run -- the Phase 5d/5e browser-checks' own data, made
	reproducible. The construction cost this run reads is no longer hand-
	posted here -- _create_construction_demo_data() (Phase 6a), called just
	before this in setup(), already put real Progress Claim-raised Purchase
	Invoices on this same building, in the same GL shape, before this
	function ever runs.
	"""
	building = frappe.db.get_value("Building", {"project": apartment.name, "building_name": "Tower A"})
	if not building:
		return

	if not frappe.db.exists("Project Cost Estimate", {"building": building}):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": building,
				"effective_from": apartment.launch_date,
				"total_estimated_cost": 500_000_000,
				"notes": "Demo estimate -- architect's pre-construction budget for Tower A, excluding land.",
			}
		).insert(ignore_permissions=True)

	# A contract already on this building before 5f ran (e.g. Kasun's, from
	# _create_sales_pipeline_demo_data) needs a recognition method too --
	# compute() throws rather than guess one for a contract left blank.
	for name in frappe.get_all(
		"Revenue Contract",
		filters={"building": building, "revenue_recognition_method": ["in", ["", None]]},
		pluck="name",
	):
		frappe.db.set_value(
			"Revenue Contract",
			name,
			{
				"revenue_recognition_method": "Over Time",
				"legal_basis_note": "Demo default -- an enforceable right to payment for work completed to date.",
			},
		)

	units = frappe.get_all(
		"Property Unit",
		filters={"building": building, "status": "Available"},
		order_by="name",
		pluck="name",
		limit_page_length=4,
	)
	if len(units) < 4:
		return

	interest_free_plan = "1% Monthly Interest-free (36mo)"
	full_payment_plan = "Full Payment on Signing"

	# Over Time, but paid in full on signing -> invoiced-to-date (100% of
	# price) runs well ahead of this period's recognised revenue (percent-
	# complete x price) -> a Contract Liability.
	liability_booking = _ensure_unit_booking(
		units[0],
		customer_name="Demo Buyer - Senali Dissanayake",
		channel_partner="Shanika Fernando",
		payment_plan_template=full_payment_plan,
		booking_fee_amount=400000,
		kyc=dict(full_name="Senali Dissanayake", nic_or_passport="887654321V", address="21 Ward Place, Colombo 07"),
		progress_to="Booked",
	)
	liability_contract = _ensure_sale_contract(liability_booking, full_payment_plan, "senali.dissanayake.demo@example.com")
	frappe.db.set_value(
		"Revenue Contract",
		f"RC-{liability_contract.name}",
		{
			"revenue_recognition_method": "Over Time",
			"legal_basis_note": "Over Time -- enforceable right to payment for work completed to date.",
		},
	)

	# Over Time, contract_date pushed past invoicing's lead-day window ->
	# nothing invoiced yet -> this period's recognised revenue runs ahead of
	# invoiced-to-date -> a Contract Asset.
	asset_booking = _ensure_unit_booking(
		units[1],
		customer_name="Demo Buyer - Dulanjali Rathnayake",
		channel_partner="Shanika Fernando",
		payment_plan_template=interest_free_plan,
		booking_fee_amount=300000,
		kyc=dict(full_name="Dulanjali Rathnayake", nic_or_passport="934567812V", address="8 Thurstan Road, Colombo 03"),
		progress_to="Booked",
	)
	asset_contract = _ensure_sale_contract(
		asset_booking, interest_free_plan, "dulanjali.rathnayake.demo@example.com", contract_date=add_months(getdate(), 2)
	)
	frappe.db.set_value(
		"Revenue Contract",
		f"RC-{asset_contract.name}",
		{
			"revenue_recognition_method": "Over Time",
			"legal_basis_note": "Over Time -- contract signed, first instalment not yet due.",
		},
	)

	# Point in Time, walked all the way to Handed Over -> recognises its full
	# balance this run regardless of how little has been invoiced.
	handed_over_booking = _ensure_unit_booking(
		units[2],
		customer_name="Demo Buyer - Chamara Bandara",
		channel_partner="Shanika Fernando",
		payment_plan_template=full_payment_plan,
		booking_fee_amount=500000,
		kyc=dict(full_name="Chamara Bandara", nic_or_passport="801234567V", address="14 Fife Road, Colombo 05"),
		progress_to="Booked",
	)
	handed_over_contract = _ensure_sale_contract(handed_over_booking, full_payment_plan, "chamara.bandara.demo@example.com")
	frappe.db.set_value(
		"Revenue Contract",
		f"RC-{handed_over_contract.name}",
		{
			"revenue_recognition_method": "Point in Time",
			"legal_basis_note": "Point in Time -- recognised in full at handover (deed registration).",
		},
	)
	if frappe.db.get_value("Property Unit", units[2], "status") == "Agreement Signed":
		unit_status.transition(units[2], "Registered", "Sale Contract", handed_over_contract.name)
		unit_status.transition(units[2], "Handed Over", "Sale Contract", handed_over_contract.name)

	# Point in Time, still short of handover -> this run recognises nothing
	# for it at all (Pending Computation) -- the "no double-posting" branch's
	# mirror image, nothing posted yet rather than already fully posted.
	pending_booking = _ensure_unit_booking(
		units[3],
		customer_name="Demo Buyer - Ishara Gunasekara",
		channel_partner="Shanika Fernando",
		payment_plan_template=full_payment_plan,
		booking_fee_amount=500000,
		kyc=dict(full_name="Ishara Gunasekara", nic_or_passport="912233445V", address="3 Reid Avenue, Colombo 07"),
		progress_to="Booked",
	)
	pending_contract = _ensure_sale_contract(pending_booking, full_payment_plan, "ishara.gunasekara.demo@example.com")
	frappe.db.set_value(
		"Revenue Contract",
		f"RC-{pending_contract.name}",
		{
			"revenue_recognition_method": "Point in Time",
			"legal_basis_note": "Point in Time -- not yet handed over, nothing recognised.",
		},
	)

	invoicing.generate_due_invoices()

	run_name = frappe.db.get_value("Revenue Run", {"building": building, "period_end_date": today()})
	if not run_name:
		run_name = revenue_run.generate(building, today())
	run = frappe.get_doc("Revenue Run", run_name)
	if run.docstatus == 0:
		run.submit()


def _create_commission_demo_data():
	"""Phase 6b: backfills a Commission Entry for every Sale Contract above
	whose Unit Booking names a channel partner -- services.sale_contract.
	on_submit() only started calling commission.create_commission_entry()
	once Phase 6b shipped, so contracts a prior demo.setup() run already
	submitted need a one-time backfill rather than relying on a resubmit
	that won't happen. Idempotent: skips a contract that already has a
	Commission Entry. Exercises the lifecycle -- one entry walked all the
	way to Paid, one Approved but unpaid, the rest left Pending -- rather
	than leaving every entry in the same state.
	"""
	customers_with_partners = (
		"Demo Buyer - Kasun Silva",
		"Demo Buyer - Senali Dissanayake",
		"Demo Buyer - Dulanjali Rathnayake",
		"Demo Buyer - Chamara Bandara",
		"Demo Buyer - Ishara Gunasekara",
	)
	for customer in customers_with_partners:
		contract_name = frappe.db.get_value("Sale Contract", {"customer": customer, "docstatus": 1}, "name")
		if not contract_name or frappe.db.exists("Commission Entry", {"sale_contract": contract_name}):
			continue
		commission.create_commission_entry(frappe.get_doc("Sale Contract", contract_name))

	def _entry_for(customer):
		contract_name = frappe.db.get_value("Sale Contract", {"customer": customer, "docstatus": 1}, "name")
		return contract_name and frappe.db.get_value("Commission Entry", {"sale_contract": contract_name}, "name")

	kasun_entry = _entry_for("Demo Buyer - Kasun Silva")
	if kasun_entry and frappe.db.get_value("Commission Entry", kasun_entry, "status") == "Pending":
		commission.approve(kasun_entry)
		commission.mark_paid(kasun_entry)

	senali_entry = _entry_for("Demo Buyer - Senali Dissanayake")
	if senali_entry and frappe.db.get_value("Commission Entry", senali_entry, "status") == "Pending":
		commission.approve(senali_entry)


def _create_sales_kpis_demo_data(housing):
	"""Phase 6c: two Sale Contracts on Palm Grove Houses -- untouched by
	_create_sales_pipeline_demo_data, which only runs against the apartment
	project -- attributed via Sale Contract's own standard `owner` field to
	the demo Sales Executive (sales.exec@realityflow.lk) _create_sales_
	access_demo_data() already created and scoped to this project. Two
	Sales Target rows for the current month -- one scoped to this project
	(beaten), one spanning all of this executive's projects (missed) --
	so the Sales Target vs Actual report shows both outcomes rather than
	an all-green or all-red demo.
	"""
	email = "sales.exec@realityflow.lk"
	period = getdate().strftime("%Y-%m")

	plan = _ensure_generated_payment_plan(
		"Standard 20% Down, 24 Months",
		plan_type="Down-payment + Monthly",
		down_payment_percent=20,
		tenure_months=24,
		description="20% on signing, the balance spread evenly over 24 months.",
	)

	buyers = (
		("Demo Buyer - Nilupul Perera", "nilupul.perera.demo@example.com", "912233445V", "7 Lake Road, Kurunegala"),
		(
			"Demo Buyer - Achini Jayawardena",
			"achini.jayawardena.demo@example.com",
			"956677889V",
			"19 Temple Lane, Kurunegala",
		),
	)
	units = frappe.get_all(
		"Property Unit",
		filters={"project": housing.name, "status": "Available"},
		order_by="name",
		pluck="name",
		limit_page_length=len(buyers),
	)
	for unit, (customer_name, contact_email, nic, address) in zip(units, buyers, strict=False):
		if frappe.db.exists("Sale Contract", {"unit": unit, "customer": customer_name, "docstatus": 1}):
			continue
		booking_doc = _ensure_unit_booking(
			unit,
			customer_name=customer_name,
			channel_partner=None,
			payment_plan_template=plan.name,
			booking_fee_amount=500000,
			kyc=dict(full_name=customer_name.split(" - ")[1], nic_or_passport=nic, address=address),
			progress_to="Booked",
		)
		contract = _ensure_sale_contract(booking_doc, plan.name, contact_email)
		frappe.db.set_value("Sale Contract", contract.name, "owner", email)

	if not frappe.db.exists(
		"Sales Target", {"sales_executive": email, "period": period, "development_project": housing.name}
	):
		frappe.get_doc(
			{
				"doctype": "Sales Target",
				"sales_executive": email,
				"period": period,
				"development_project": housing.name,
				"target_amount": 50_000_000,
				"target_units": 1,
			}
		).insert(ignore_permissions=True)

	if not frappe.db.exists(
		"Sales Target",
		{"sales_executive": email, "period": period, "development_project": ["in", ["", None]]},
	):
		frappe.get_doc(
			{
				"doctype": "Sales Target",
				"sales_executive": email,
				"period": period,
				"target_amount": 300_000_000,
				"target_units": 10,
			}
		).insert(ignore_permissions=True)


def _create_cancellation_demo_data(apartment):
	"""Phase 8b: a partially-paid Sale Contract, then cancelled with the
	default forfeiture -- exercises services.cancellation.py against real
	demo data end to end (forfeiture split, the Contract Liability
	clear-down Journal Entry, unit back to Available). Deliberately a
	dedicated unit/customer, not one of the other demo flows' own
	contracts -- their own idempotency checks and later demo steps
	(invoicing, commissions, KPIs) assume those contracts stay submitted.
	No Revenue Run ever touches this unit, so its auto-created Revenue
	Contract has nothing recognised yet -- this exercises the "nothing to
	reverse" path through _post_revenue_reversal_journal_entry, which the
	Phase 6/7 project's own revenue_run demo contract already covers from
	the other direction (something recognised, needing a real reversal --
	see test_cancellation.py, not demo data, for that case).
	"""
	customer_name = "Demo Buyer - Nadeesha Rathnayake (cancelled)"
	if frappe.db.exists("Contract Cancellation", {"customer": customer_name}):
		return

	units = frappe.get_all(
		"Property Unit",
		filters={"project": apartment.name, "status": "Available"},
		order_by="name",
		pluck="name",
		limit_page_length=1,
	)
	if not units:
		return

	plan = _ensure_generated_payment_plan(
		"Standard 20% Down, 24 Months",
		plan_type="Down-payment + Monthly",
		down_payment_percent=20,
		tenure_months=24,
		description="20% on signing, the balance spread evenly over 24 months.",
	)

	booking_doc = _ensure_unit_booking(
		units[0],
		customer_name=customer_name,
		channel_partner=None,
		payment_plan_template=plan.name,
		booking_fee_amount=250000,
		kyc=dict(full_name="Nadeesha Rathnayake", nic_or_passport="887654321V", address="9 Marine Drive, Colombo 06"),
		progress_to="Booked",
	)
	contract = _ensure_sale_contract(booking_doc, plan.name, "nadeesha.rathnayake.demo@example.com")

	invoicing.generate_due_invoices()
	row = frappe.get_all(
		"Sale Contract Payment Schedule",
		filters={"parent": contract.name, "parenttype": "Sale Contract", "sales_invoice": ["is", "set"], "paid_amount": 0},
		fields=["payment_amount"],
		order_by="due_date",
		limit_page_length=1,
	)
	if row:
		invoicing.record_payment(contract.name, round(flt(row[0].payment_amount) * 0.5, 2), mode_of_payment="Cash")

	doc = frappe.new_doc("Contract Cancellation")
	doc.sale_contract = contract.name
	doc.reason = "Demo: buyer withdrew after partial payment."
	doc.insert(ignore_permissions=True)
	doc.submit()


def _create_unit_transfer_demo_data(apartment):
	"""Phase 8c: a buyer upgrading mid-contract from a Studio to a 1 Bedroom
	unit -- exercises services.unit_transfer.py end to end against real demo
	data (both units' status flips, the unpaid payment-schedule tail
	regenerated against the larger unit's price, the contract's own Revenue
	Contract following the unit/building change). Dedicated unit/customer
	pair, same reasoning as _create_cancellation_demo_data above -- and
	guarded on the customer's own existence rather than on either unit,
	since a rerun would otherwise pick a *different* still-Available unit of
	the same product and create a second customer/contract/transfer chain
	every time.
	"""
	customer_name = "Demo Buyer - Ruwan Jayasuriya (upgraded)"
	if frappe.db.exists("Customer", customer_name):
		return

	from_units = frappe.get_all(
		"Property Unit",
		filters={"project": apartment.name, "project_product": "YOLO-STUDIO", "status": "Available"},
		order_by="name",
		pluck="name",
		limit_page_length=1,
	)
	to_units = frappe.get_all(
		"Property Unit",
		filters={"project": apartment.name, "project_product": "YOLO-1BR", "status": "Available"},
		order_by="name",
		pluck="name",
		limit_page_length=1,
	)
	if not from_units or not to_units:
		return

	plan = _ensure_generated_payment_plan(
		"Standard 20% Down, 24 Months",
		plan_type="Down-payment + Monthly",
		down_payment_percent=20,
		tenure_months=24,
		description="20% on signing, the balance spread evenly over 24 months.",
	)

	booking_doc = _ensure_unit_booking(
		from_units[0],
		customer_name=customer_name,
		channel_partner=None,
		payment_plan_template=plan.name,
		booking_fee_amount=250000,
		kyc=dict(full_name="Ruwan Jayasuriya", nic_or_passport="776655443V", address="22 Flower Road, Colombo 07"),
		progress_to="Booked",
	)
	contract = _ensure_sale_contract(booking_doc, plan.name, "ruwan.jayasuriya.demo@example.com")

	invoicing.generate_due_invoices()
	row = frappe.get_all(
		"Sale Contract Payment Schedule",
		filters={"parent": contract.name, "parenttype": "Sale Contract", "sales_invoice": ["is", "set"], "paid_amount": 0},
		fields=["payment_amount"],
		order_by="due_date",
		limit_page_length=1,
	)
	if row:
		invoicing.record_payment(contract.name, flt(row[0].payment_amount), mode_of_payment="Cash")

	to_unit_price = frappe.db.get_value("Property Unit", to_units[0], "list_price")

	doc = frappe.new_doc("Unit Transfer")
	doc.sale_contract = contract.name
	doc.to_unit = to_units[0]
	doc.reason = "Demo: buyer upgraded from a Studio to a 1 Bedroom unit."
	doc.new_agreed_price = to_unit_price
	doc.insert(ignore_permissions=True)
	doc.submit()


def _ensure_construction_cost_account():
	"""A single is_construction_cost-flagged account for all of Tower A's
	demo construction spend -- a real build would flag several (materials,
	labour, ...); one is enough here since services/revenue.py and
	services/construction.py both sum across every such account regardless
	of count."""
	account_name = "Construction Costs - Demo"
	abbr = frappe.db.get_value("Company", COMPANY, "abbr")
	full_name = f"{account_name} - {abbr}"
	if frappe.db.exists("Account", full_name):
		return full_name

	parent = frappe.db.get_value("Account", {"company": COMPANY, "account_name": "Direct Expenses", "is_group": 1})
	doc = frappe.new_doc("Account")
	doc.account_name = account_name
	doc.company = COMPANY
	doc.parent_account = parent
	doc.is_group = 0
	doc.account_type = "Cost of Goods Sold"
	doc.account_currency = frappe.db.get_value("Company", COMPANY, "default_currency")
	doc.is_construction_cost = 1
	doc.insert(ignore_permissions=True)
	return doc.name


def _ensure_supplier_group(group_name):
	if frappe.db.exists("Supplier Group", group_name):
		return group_name
	frappe.get_doc(
		{
			"doctype": "Supplier Group",
			"supplier_group_name": group_name,
			"parent_supplier_group": "All Supplier Groups",
			"is_group": 0,
		}
	).insert(ignore_permissions=True)
	return group_name


def _ensure_contractor(supplier_name):
	if frappe.db.exists("Supplier", supplier_name):
		return supplier_name
	frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": supplier_name,
			"supplier_type": "Company",
			"supplier_group": _ensure_supplier_group("Contractor"),
		}
	).insert(ignore_permissions=True)
	return supplier_name


def _ensure_cost_code(building, code, description):
	name = f"{building}-{code}"
	if frappe.db.exists("Cost Code", name):
		return name
	frappe.get_doc(
		{
			"doctype": "Cost Code",
			"building": building,
			"code": code,
			"description": description,
		}
	).insert(ignore_permissions=True)
	return name


def _create_construction_demo_data(apartment):
	"""Phase 6a: exercises services/construction.py end-to-end against YOLO
	Residencies' Tower A -- two Cost Codes, a Bill of Quantities, a Variation
	Order, two submitted Progress Claims (each raising a real Purchase
	Invoice against the same is_construction_cost account/Building dimension
	Phase 5's cost_incurred_to_date() already reads), and a Retention Release
	against the first claim. Runs before _create_revenue_run_demo_data() so
	that function's Revenue Run reads real cost -- no more hand-posted
	Journal Entry standing in for it.
	"""
	building = frappe.db.get_value("Building", {"project": apartment.name, "building_name": "Tower A"})
	if not building or frappe.db.exists("Bill of Quantities", {"building": building}):
		return

	substructure = _ensure_cost_code(building, "SUBS", "Substructure & Foundations")
	superstructure = _ensure_cost_code(building, "SUPR", "Superstructure & Structural Frame")

	frappe.get_doc(
		{
			"doctype": "Bill of Quantities",
			"building": building,
			"effective_from": apartment.launch_date,
			"items": [
				{
					"cost_code": substructure,
					"description": "Foundation excavation & concrete",
					"unit_of_measure": "m3",
					"quantity": 5000,
					"rate": 50000,
				},
				{
					"cost_code": superstructure,
					"description": "RC frame & columns",
					"unit_of_measure": "m3",
					"quantity": 3000,
					"rate": 40000,
				},
			],
			"notes": "Demo BOQ -- architect's pre-construction bill, excluding land.",
		}
	).insert(ignore_permissions=True)

	frappe.get_doc(
		{
			"doctype": "Variation Order",
			"building": building,
			"cost_code": superstructure,
			"effective_from": add_months(getdate(), -5),
			"revised_quantity": 200,
			"revised_rate": 40000,
			"reason": "Additional structural reinforcement per engineer's instruction.",
		}
	).insert(ignore_permissions=True)

	contractor = _ensure_contractor("Ceylon Construction (Pvt) Ltd")
	cost_account = _ensure_construction_cost_account()

	# Dated within the current year, not against apartment.launch_date --
	# _ensure_fiscal_year() only ever creates a Fiscal Year for today's year
	# (no Setup Wizard means no Fiscal Year at all otherwise), so an older/
	# earlier-dated claim would fail Frappe's own "Date is not in any active
	# Fiscal Year" check.
	claim_1 = frappe.get_doc(
		{
			"doctype": "Progress Claim",
			"building": building,
			"cost_code": substructure,
			"contractor": contractor,
			"period_end_date": add_months(getdate(), -10),
			"construction_expense_account": cost_account,
			"certified_value": 220_000_000,
			"retention_percent": 10,
		}
	).insert(ignore_permissions=True)
	claim_1.submit()

	claim_2 = frappe.get_doc(
		{
			"doctype": "Progress Claim",
			"building": building,
			"cost_code": superstructure,
			"contractor": contractor,
			"period_end_date": add_months(getdate(), -4),
			"construction_expense_account": cost_account,
			"certified_value": 90_000_000,
			"retention_percent": 10,
		}
	).insert(ignore_permissions=True)
	claim_2.submit()

	frappe.get_doc(
		{
			"doctype": "Retention Release",
			"progress_claim": claim_1.name,
			"release_date": add_months(getdate(), -2),
			"release_amount": flt(claim_1.retention_held) / 2,
		}
	).insert(ignore_permissions=True).submit()


def _ensure_material_supplier(supplier_name):
	if frappe.db.exists("Supplier", supplier_name):
		return supplier_name
	frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": supplier_name,
			"supplier_type": "Company",
			"supplier_group": _ensure_supplier_group("Material Supplier"),
		}
	).insert(ignore_permissions=True)
	return supplier_name


def _ensure_demo_item(item_code, *, item_group, uom):
	if frappe.db.exists("Item", item_code):
		return item_code
	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": item_code,
			"item_group": item_group,
			"stock_uom": uom,
			"is_stock_item": 0,
			"is_purchase_item": 1,
			"is_sales_item": 0,
		}
	).insert(ignore_permissions=True)
	return item_code


def _create_procurement_demo_data(apartment):
	"""Phase 7a: Procurement is desk-navigation-only (Supplier/Purchase
	Order/RFQ already exist in ERPNext's own Buying module -- see
	docs/PHASE7_PLAN.md) but needs at least one realistic Purchase Order so
	the new Procurement workspace isn't empty on a fresh demo. Tagged to the
	same Tower A building dimension _create_construction_demo_data() uses, so
	it shows up next to that building's Progress Claims in the Commitment
	Register.
	"""
	building = frappe.db.get_value("Building", {"project": apartment.name, "building_name": "Tower A"})
	if not building or frappe.db.exists("Purchase Order", {"building": building}):
		return

	supplier = _ensure_material_supplier("Lanka Readymix Ltd")
	item = _ensure_demo_item("Ready-Mix Concrete", item_group="Raw Material", uom="Cubic Meter")

	po = frappe.get_doc(
		{
			"doctype": "Purchase Order",
			"supplier": supplier,
			"company": COMPANY,
			"schedule_date": getdate(),
			"building": building,
			"items": [
				{
					"item_code": item,
					"qty": 400,
					"rate": 35_500,
					"schedule_date": getdate(),
				}
			],
		}
	)
	po.insert(ignore_permissions=True)
	po.submit()


def _ensure_channel_partner(partner_name, **fields):
	if frappe.db.exists("Channel Partner", partner_name):
		return frappe.get_doc("Channel Partner", partner_name)
	doc = frappe.new_doc("Channel Partner")
	doc.partner_name = partner_name
	doc.update(fields)
	doc.insert(ignore_permissions=True)
	return doc


def _ensure_generated_payment_plan(
	template_name, *, plan_type, down_payment_percent, tenure_months, description
):
	if frappe.db.exists("Payment Plan Template", template_name):
		return frappe.get_doc("Payment Plan Template", template_name)
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = template_name
	doc.plan_type = plan_type
	doc.down_payment_percent = down_payment_percent
	doc.tenure_months = tenure_months
	doc.description = description
	doc.insert(ignore_permissions=True)
	payment_plan_template.generate_schedule(doc.name)
	doc.reload()
	return doc


def _ensure_custom_payment_plan(template_name):
	if frappe.db.exists("Payment Plan Template", template_name):
		return frappe.get_doc("Payment Plan Template", template_name)
	if not frappe.db.exists("Payment Terms Template", template_name):
		terms = frappe.new_doc("Payment Terms Template")
		terms.template_name = template_name
		terms.append(
			"terms",
			{
				"description": "Full payment",
				"invoice_portion": 100,
				"due_date_based_on": "Day(s) after invoice date",
				"credit_days": 0,
			},
		)
		terms.insert(ignore_permissions=True)
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = template_name
	doc.plan_type = "Custom"
	doc.payment_terms_template = template_name
	doc.description = "Paid in full on signing -- no instalments."
	doc.insert(ignore_permissions=True)
	return doc


def _ensure_unit_booking(
	unit, *, customer_name, channel_partner, payment_plan_template, booking_fee_amount, kyc, progress_to
):
	existing = frappe.get_all(
		"Unit Booking", filters={"unit": unit, "status": ["!=", "Cancelled"]}, limit=1, pluck="name"
	)
	if existing:
		return frappe.get_doc("Unit Booking", existing[0])

	if frappe.db.exists("Customer", customer_name):
		customer = customer_name
	else:
		customer_doc = frappe.new_doc("Customer")
		customer_doc.customer_name = customer_name
		customer_doc.customer_type = "Individual"
		customer_doc.customer_group = "Individual"
		customer_doc.territory = "Sri Lanka"
		customer_doc.insert(ignore_permissions=True)
		customer = customer_doc.name

	doc = frappe.new_doc("Unit Booking")
	doc.unit = unit
	doc.customer = customer
	doc.channel_partner = channel_partner
	doc.payment_plan_template = payment_plan_template
	doc.booking_fee_amount = booking_fee_amount
	doc.kyc_full_name = kyc["full_name"]
	doc.kyc_nic_or_passport = kyc["nic_or_passport"]
	doc.kyc_address = kyc["address"]
	doc.insert(ignore_permissions=True)

	# A distinct shade per booking, not a fixed one -- save_file() dedupes by
	# content hash, and a fixed color would make every booking's "own" KYC
	# file actually resolve to whichever booking's File record was created
	# first.
	shade = 200 + sum(doc.name.encode()) % 56
	file_doc = save_file(
		f"{doc.name}-kyc.jpg",
		_placeholder_jpeg_bytes((shade, shade, shade)),
		"Unit Booking",
		doc.name,
		is_private=1,
	)
	doc.db_set("kyc_document", file_doc.file_url, update_modified=False)

	if progress_to in ("KYC Pending", "Booked"):
		booking.submit_for_kyc(doc.name)
		booking.record_booking_fee(doc.name, mode_of_payment="Cash")
	if progress_to == "Booked":
		booking.confirm_booking(doc.name)

	doc.reload()
	return doc


def _ensure_sale_contract(unit_booking, payment_plan_template, contact_email, contract_date=None):
	"""Phase 2c: carries a Booked Unit Booking the rest of the way -- a
	submitted Sale Contract, the unit at Agreement Signed, its Revenue
	Contract stub, and portal access granted so /my-units -> /orders/<name>
	has a real monthly schedule to show.

	contract_date defaults to today (the doctype's own default) -- Phase 5f
	backdates/forward-dates it for some demo contracts so their payment
	schedule rows land on either side of invoicing's lead-day window, giving
	the new revenue reports a real not-yet-invoiced row to show, not just
	invoiced ones.
	"""
	existing = frappe.get_all(
		"Sale Contract",
		filters={"unit_booking": unit_booking.name, "docstatus": ["!=", 2]},
		limit=1,
		pluck="name",
	)
	if existing:
		return frappe.get_doc("Sale Contract", existing[0])

	customer = frappe.get_doc("Customer", unit_booking.customer)
	if not customer.customer_primary_contact:
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": customer.customer_name,
				"email_ids": [{"email_id": contact_email, "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": customer.name}],
			}
		)
		contact.insert(ignore_permissions=True)
		customer.customer_primary_contact = contact.name
		customer.save(ignore_permissions=True)
		customer.reload()

	unit = frappe.get_doc("Property Unit", unit_booking.unit)

	doc = frappe.new_doc("Sale Contract")
	doc.unit = unit_booking.unit
	doc.customer = customer.name
	doc.unit_booking = unit_booking.name
	doc.agreed_price = unit.list_price
	doc.payment_plan_template = payment_plan_template
	if contract_date:
		doc.contract_date = contract_date
	doc.insert(ignore_permissions=True)
	doc.submit()

	portal.grant_portal_access_for_sale_contract(doc.name)
	return doc


def _create_land_products_and_units(project):
	for perches, count, price_per_perch in ((8, 10, 950000), (10, 25, 900000), (15, 25, 850000)):
		code = f"GFG-PLOT-{perches}P"
		product = _new_product(
			code,
			project=project.name,
			product_name=f"Land Plot - {perches} perch",
			category="Plot",
			plot_extent_perches_min=perches,
			plot_extent_perches_max=perches,
		)
		for i in range(1, count + 1):
			unit_code = f"{project.name}-PLOT-{perches}P-{i:03d}"
			status = "Available" if random.random() > 0.35 else random.choice(["Booked", "Agreement Signed"])
			_new_unit(
				unit_code,
				project=project.name,
				project_product=product.name,
				floor_no=0,
				status=status,
				plot_extent_perches=perches,
				frontage_ft=30 + perches,
				facing=random.choice(["North", "South", "East", "West"]),
				list_price=perches * price_per_perch,
				mesh_name=f"PLOT_{i:03d}",
			)
		product.reload()
		product.recompute_price()


def _create_housing_products_and_units(project):
	for type_name, code, bedrooms, area, price, count in (
		("House Type A", "PGH-TYPE-A", 3, 1450, 32000000, 10),
		("House Type B", "PGH-TYPE-B", 4, 1900, 42000000, 10),
	):
		product = _new_product(
			code,
			project=project.name,
			product_name=type_name,
			category="House",
			bedrooms=bedrooms,
			bathrooms=bedrooms - 1,
			area_carpet_min=area,
			area_carpet_max=area,
			plot_extent_perches_min=10,
			plot_extent_perches_max=10,
		)
		for i in range(1, count + 1):
			unit_code = f"{project.name}-{code}-{i:02d}"
			status = (
				"Available"
				if random.random() > 0.4
				else random.choice(["Booked", "Agreement Signed", "Reserved"])
			)
			_new_unit(
				unit_code,
				project=project.name,
				project_product=product.name,
				floor_no=0,
				status=status,
				area_carpet=area,
				plot_extent_perches=10,
				facing=random.choice(["North", "South", "East", "West"]),
				list_price=price,
				mesh_name=f"HOUSE_{code}_{i:02d}",
			)
		product.reload()
		product.recompute_price()


def _placeholder_mp4_bytes(label):
	# Synthesized locally with ffmpeg's lavfi test sources -- no network call,
	# unlike an external stock-video URL, so this also plays in a sandboxed
	# browser-check with no outbound video host on the allowlist.
	import subprocess
	import tempfile

	with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
		subprocess.run(
			[
				"ffmpeg",
				"-f",
				"lavfi",
				"-i",
				"testsrc=size=640x360:duration=3:rate=10",
				"-f",
				"lavfi",
				"-i",
				"anullsrc",
				"-shortest",
				"-y",
				tmp.name,
			],
			check=True,
			capture_output=True,
		)
		return tmp.read()


def _create_unit_media_demo_data(project):
	"""Phase 4d: give a couple of units unit-scoped Gallery Items (one Video,
	a few Photos) so the Property Unit form's walkthrough block has something
	real to show in a browser check."""
	units = frappe.get_all(
		"Property Unit", filters={"project": project.name, "active": 1}, order_by="name", limit_page_length=2
	)
	if not units:
		return

	for i, unit in enumerate(units):
		if frappe.db.exists("Gallery Item", {"property_unit": unit.name}):
			continue

		video = frappe.new_doc("Gallery Item")
		video.project = project.name
		video.property_unit = unit.name
		video.media_type = "Video"
		video.source = "Own Photographer"
		video.usage_rights = "Internal"
		video.status = "Approved for Use"
		video.is_hero = 1
		video.insert(ignore_permissions=True)

		video_file = save_file(
			f"{unit.name}-demo-walkthrough.mp4",
			_placeholder_mp4_bytes(unit.name),
			"Gallery Item",
			video.name,
			is_private=0,
		)
		video.video_url = video_file.file_url
		video.save(ignore_permissions=True)

		for j in range(2):
			photo = frappe.new_doc("Gallery Item")
			photo.project = project.name
			photo.property_unit = unit.name
			photo.media_type = "Photo"
			photo.source = "Own Photographer"
			photo.usage_rights = "Internal"
			photo.room_type = "Living" if j == 0 else "Kitchen"
			photo.status = "Approved for Use"
			photo.sort_order = j + 1
			photo.insert(ignore_permissions=True)

			file_doc = save_file(
				f"{unit.name}-demo-unit-photo-{j}.jpg",
				_placeholder_jpeg_bytes((201, 163, 75) if i == 0 else (60, 90, 70)),
				"Gallery Item",
				photo.name,
				is_private=0,
			)
			photo.image = file_doc.file_url
			photo.save(ignore_permissions=True)


def _placeholder_jpeg_bytes(color):
	buf = io.BytesIO()
	Image.new("RGB", (1920, 1080), color).save(buf, format="JPEG", quality=70)
	return buf.getvalue()


def _create_gallery_items(project, count=20):
	existing = frappe.db.count("Gallery Item", {"project": project.name})
	if existing >= count:
		return

	colors = [(201, 163, 75), (20, 20, 24), (60, 90, 70), (120, 100, 60)]
	consent = None

	for i in range(count):
		media_type = random.choice(MEDIA_TYPES)
		source = random.choice(GALLERY_SOURCES)
		has_people = media_type in ("Lifestyle",) and random.random() > 0.5
		if has_people and not consent:
			consent = frappe.new_doc("Media Consent")
			consent.person_name = "Demo Model"
			consent.consent_type = "Model Release"
			consent.consent_file = "/files/demo-consent-placeholder.txt"
			consent.granted_on = "2025-01-01"
			consent.insert(ignore_permissions=True)

		item = frappe.new_doc("Gallery Item")
		item.project = project.name
		item.media_type = media_type
		item.source = source
		item.usage_rights = random.choice(["Internal", "Website", "Social", "Ads"])
		item.is_artist_impression = 1 if source == "Architect Render" else 0
		item.has_people = 1 if has_people else 0
		item.consent = consent.name if has_people else None
		item.room_type = random.choice(ROOM_TYPES) if media_type == "Photo" else None
		item.time_of_day = random.choice(TIMES_OF_DAY)
		item.status = "Approved for Use" if random.random() > 0.2 else "Uploaded"
		item.is_hero = 1 if i == 0 else 0
		item.sort_order = i
		item.insert(ignore_permissions=True)

		file_doc = save_file(
			f"{project.name}-demo-{i}.jpg",
			_placeholder_jpeg_bytes(random.choice(colors)),
			"Gallery Item",
			item.name,
			is_private=0,
		)
		item.image = file_doc.file_url
		item.save(ignore_permissions=True)

		if i == 0:
			project.hero_image = file_doc.file_url
			project.save(ignore_permissions=True)


def _create_unit_qr_demo_data(apartment):
	"""Phase 6d: a QR code for two YOLO Residencies units -- one with no
	Sale Contract yet (the plain /explore/<slug>?unit= link) and one that
	already has a submitted contract (gains the &contract= buyer-status
	link), so both shapes of the payload are exercised by real demo data,
	not just a unit code. Idempotent -- skips a unit that already has
	qr_code set.
	"""
	plain_unit = frappe.db.get_value(
		"Property Unit",
		{"project": apartment.name, "status": "Available", "qr_code": ["in", ["", None]]},
		"name",
	)
	if plain_unit:
		unit_qr.generate_unit_qr(plain_unit)

	sold_unit = frappe.db.get_value("Sale Contract", {"project": apartment.name, "docstatus": 1}, "unit")
	if sold_unit and not frappe.db.get_value("Property Unit", sold_unit, "qr_code"):
		unit_qr.generate_unit_qr(sold_unit)
