"""3D explorer payloads only expose public information."""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services.explorer import get_explorer_data, get_explorer_status
from prime_estate.tests.utils import make_gallery_item, make_product, make_project, make_unit

PROJECT = "_Test Explorer Project"


class TestExplorer(IntegrationTestCase):
	def setUp(self):
		make_project(PROJECT)
		for name in frappe.get_all("Property Unit", filters={"project": PROJECT}, pluck="name"):
			frappe.delete_doc("Property Unit", name, force=True)
		self.product = make_product(PROJECT, "2BR", "2 Bedroom", bedrooms=2, bathrooms=2).name

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_public_statuses_and_prices(self):
		make_unit("_T-EX-1", PROJECT, self.product, 30_000_000, building="Tower A", floor=1)
		make_unit("_T-EX-2", PROJECT, self.product, 31_000_000, status="Held", building="Tower A", floor=1)
		make_unit(
			"_T-EX-3",
			PROJECT,
			self.product,
			32_000_000,
			status="Agreement Signed",
			building="Tower A",
			floor=2,
		)
		make_unit("_T-EX-4", PROJECT, self.product, 33_000_000, status="Blocked", building="Tower A", floor=2)
		data = get_explorer_data(PROJECT)
		units = {u["code"]: u for u in data["units"]}
		self.assertEqual(units["_T-EX-1"]["status"], "available")
		self.assertEqual(units["_T-EX-1"]["price"], 30_000_000)
		self.assertEqual(units["_T-EX-2"]["status"], "reserved")  # internal "Held" is not exposed
		self.assertEqual(units["_T-EX-3"]["status"], "sold")
		self.assertEqual(units["_T-EX-4"]["status"], "unreleased")
		for code in ("_T-EX-2", "_T-EX-3", "_T-EX-4"):
			self.assertIsNone(units[code]["price"], code)  # price only for available units
		self.assertEqual(
			data["counts"], {"available": 1, "reserved": 1, "sold": 1, "unreleased": 1, "total": 4}
		)
		self.assertNotIn("list_price", units["_T-EX-1"])

	def test_status_follows_erp_changes(self):
		unit = make_unit("_T-EX-5", PROJECT, self.product, 30_000_000)
		self.assertEqual(get_explorer_status(PROJECT)["units"]["_T-EX-5"], ["available", 30_000_000])
		unit.status = "Booked"
		unit.save()
		self.assertEqual(get_explorer_status(PROJECT)["units"]["_T-EX-5"], ["sold", None])

	def test_interior_ideas_only_from_website_approved_media(self):
		make_unit("_T-EX-6", PROJECT, self.product, 30_000_000)
		ok = make_gallery_item(
			PROJECT,
			seed=201,
			product=self.product,
			room_type="Living",
			media_type="Render",
			source="Architect Render",
			use_website=1,
		)
		make_gallery_item(
			PROJECT, status="Uploaded", seed=202, product=self.product, room_type="Kitchen", use_website=1
		)
		make_gallery_item(PROJECT, seed=203, product=self.product, room_type="Bedroom")  # internal only
		product = next(p for p in get_explorer_data(PROJECT)["products"] if p["name"] == self.product)
		self.assertEqual([i["title"] for i in product["ideas"]], [ok.title])
		self.assertTrue(product["ideas"][0]["ai"])
		self.assertEqual(product["ideas_label"], "Interior ideas")

	def test_guest_cannot_see_unpublished_or_disabled_project(self):
		hidden = make_project("_Test Explorer Hidden", published=0)
		off = make_project("_Test Explorer Off", explorer_enabled=0)
		frappe.set_user("Guest")
		for name in (hidden.name, off.name):
			with self.assertRaises(frappe.DoesNotExistError):
				get_explorer_data(name)
		self.assertTrue(get_explorer_data(PROJECT)["project"]["title"])

	def test_floor_plans(self):
		from prime_estate.services.floorplan import default_plan, parse_plan

		plan = default_plan({"bedrooms": 2, "bathrooms": 2, "super_area_min": 900})
		self.assertTrue(plan["generated"])
		types = [r["type"] for r in plan["rooms"]]
		self.assertEqual(types.count("bedroom"), 2)
		self.assertEqual(types.count("bath"), 2)
		self.assertIn("balcony", types)
		inside = sum(r["w"] * r["d"] for r in plan["rooms"] if r["type"] != "balcony")
		self.assertAlmostEqual(inside, plan["w"] * plan["d"], delta=0.5)  # rooms tile the unit, no gaps
		self.assertEqual([r["type"] for r in default_plan({"bedrooms": 0})["rooms"]].count("bedroom"), 0)

		real = parse_plan('{"rooms": [{"name": "Hall", "type": "living", "x": 0, "y": 0, "w": 5, "d": 4}]}')
		self.assertFalse(real["generated"])
		self.assertEqual((real["w"], real["d"]), (5, 4))
		self.assertIsNone(parse_plan('{"rooms": [{"x": 0}]}'))

		make_unit("_T-EX-7", PROJECT, self.product, 30_000_000)
		product = next(p for p in get_explorer_data(PROJECT)["products"] if p["name"] == self.product)
		self.assertTrue(product["plan"]["generated"])
		plot = make_product(PROJECT, "P10", "Plot 10", category="Plot")
		data = get_explorer_data(PROJECT)
		self.assertIsNone(next(p for p in data["products"] if p["name"] == plot.name)["plan"])
