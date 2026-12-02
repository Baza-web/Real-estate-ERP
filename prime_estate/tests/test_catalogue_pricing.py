"""Price-from always equals the cheapest Available unit; products show correct live counts."""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.tests.utils import make_product, make_project, make_unit

PROJECT = "_Test Pricing Project"


class TestCataloguePricing(IntegrationTestCase):
	def setUp(self):
		make_project(PROJECT)
		for name in frappe.get_all("Property Unit", filters={"project": PROJECT}, pluck="name"):
			frappe.delete_doc("Property Unit", name, force=True)
		self.studio = make_product(PROJECT, "STU", "Studio").name
		self.two_br = make_product(PROJECT, "2BR", "2 Bedroom", bedrooms=2, bathrooms=2).name

	def test_price_from_is_cheapest_available_unit(self):
		make_unit("_T-PR-1", PROJECT, self.studio, 20_000_000)
		make_unit("_T-PR-2", PROJECT, self.studio, 18_000_000, status="Booked")  # cheaper but sold
		make_unit("_T-PR-3", PROJECT, self.studio, 19_000_000)
		make_unit("_T-PR-4", PROJECT, self.two_br, 35_000_000)

		studio = frappe.get_doc("Project Product", self.studio)
		self.assertEqual(studio.price_from, 19_000_000)
		self.assertEqual(studio.price_to, 20_000_000)
		self.assertEqual((studio.units_total, studio.units_available), (3, 2))
		self.assertEqual(studio.availability_label, "2 of 3 available")

		project = frappe.get_doc("Development Project", PROJECT)
		self.assertEqual(project.price_from, 19_000_000)
		self.assertEqual(project.price_to, 35_000_000)
		self.assertEqual((project.total_units, project.available_units), (4, 3))
		self.assertEqual(project.sold_percent, 25.0)

	def test_rollup_follows_status_changes_and_deletes(self):
		cheap = make_unit("_T-PR-5", PROJECT, self.studio, 15_000_000)
		make_unit("_T-PR-6", PROJECT, self.studio, 16_000_000)
		self.assertEqual(frappe.db.get_value("Project Product", self.studio, "price_from"), 15_000_000)

		cheap.status = "Reserved"
		cheap.save()
		self.assertEqual(frappe.db.get_value("Project Product", self.studio, "price_from"), 16_000_000)

		frappe.delete_doc("Property Unit", "_T-PR-6")
		studio = frappe.get_doc("Project Product", self.studio)
		self.assertEqual(studio.price_from, 0)
		self.assertEqual(studio.availability_label, "Sold out")

	def test_blocked_units_excluded_from_totals(self):
		make_unit("_T-PR-7", PROJECT, self.two_br, 30_000_000)
		make_unit("_T-PR-8", PROJECT, self.two_br, 31_000_000, status="Blocked")
		two_br = frappe.get_doc("Project Product", self.two_br)
		self.assertEqual((two_br.units_total, two_br.units_available), (1, 1))

	def test_moving_unit_between_products_updates_both(self):
		unit = make_unit("_T-PR-9", PROJECT, self.studio, 17_000_000)
		unit.product = self.two_br
		unit.save()
		self.assertEqual(frappe.db.get_value("Project Product", self.studio, "units_total"), 0)
		self.assertEqual(frappe.db.get_value("Project Product", self.two_br, "units_total"), 1)

	def test_unit_product_must_belong_to_project(self):
		other = make_project("_Test Other Project")
		other_product = make_product(other.name, "1BR").name
		with self.assertRaises(frappe.ValidationError):
			make_unit("_T-PR-10", PROJECT, other_product, 10_000_000)

	def test_price_fields_are_read_only(self):
		meta = frappe.get_meta("Project Product")
		for field in ("price_from", "price_to", "units_total", "units_available"):
			self.assertTrue(meta.get_field(field).read_only, field)
		self.assertTrue(frappe.get_meta("Development Project").get_field("price_from").read_only)


class TestProjectAndProduct(IntegrationTestCase):
	def test_route_and_product_naming(self):
		project = make_project("_Test Route Project")
		self.assertTrue(project.route.startswith("projects/"))
		self.assertTrue(project.route.endswith("test-route-project"))
		product = make_product(project.name, "2 br!", "2 Bedroom")
		self.assertEqual(product.name, "_Test Route Project-2BR")
		self.assertEqual(product.product_code, "2BR")

	def test_plot_cannot_have_bedrooms(self):
		project = make_project("_Test Land Project", project_type="Land")
		with self.assertRaises(frappe.ValidationError):
			make_product(project.name, "P10", "Plot 10", category="Plot", bedrooms=2)

	def test_area_ranges_validated(self):
		project = make_project("_Test Area Project")
		with self.assertRaises(frappe.ValidationError):
			make_product(project.name, "1BR", super_area_min=900, super_area_max=600)

	def test_invalid_geojson_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			make_project("_Test Geo Project", site_boundary_geojson="[1, 2]")
