import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import pricing
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestPricing(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def _new_project_and_product(self):
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		return suffix, project, product

	def test_price_from_matches_cheapest_available_unit(self):
		suffix, project, product = self._new_project_and_product()
		make_unit(project.name, product.name, f"{suffix}-a", status="Available", list_price=1_000_000)
		make_unit(project.name, product.name, f"{suffix}-b", status="Available", list_price=500_000)
		# Cheaper than both, but Agreement Signed (no longer available) -- must NOT pull price_from down.
		make_unit(project.name, product.name, f"{suffix}-c", status="Agreement Signed", list_price=1)

		totals = pricing.product_unit_totals(product.name)
		self.assertEqual(totals.price_from, 500_000)
		self.assertEqual(totals.price_to, 1_000_000)
		self.assertEqual(totals.total_units, 3)
		self.assertEqual(totals.available_units, 2)

	def test_inactive_units_are_excluded(self):
		suffix, project, product = self._new_project_and_product()
		make_unit(project.name, product.name, f"{suffix}-a", status="Available", list_price=900_000)
		make_unit(project.name, product.name, f"{suffix}-b", status="Available", list_price=1, active=0)

		totals = pricing.product_unit_totals(product.name)
		self.assertEqual(totals.price_from, 900_000)
		self.assertEqual(totals.total_units, 1)

	def test_no_available_units_gives_zero_range(self):
		suffix, project, product = self._new_project_and_product()
		make_unit(project.name, product.name, f"{suffix}-a", status="Agreement Signed", list_price=1_000_000)

		totals = pricing.product_unit_totals(product.name)
		self.assertEqual(totals.price_from, 0)
		self.assertEqual(totals.price_to, 0)
		self.assertEqual(totals.available_units, 0)

	def test_project_price_range_spans_all_its_products(self):
		suffix, project, product_a = self._new_project_and_product()
		product_b = make_product(project.name, f"{suffix}-b")
		make_unit(project.name, product_a.name, f"{suffix}-a1", status="Available", list_price=2_000_000)
		make_unit(project.name, product_b.name, f"{suffix}-b1", status="Available", list_price=8_000_000)

		price_range = pricing.project_unit_totals(project.name)
		self.assertEqual(price_range.price_from, 2_000_000)
		self.assertEqual(price_range.price_to, 8_000_000)

	def test_development_project_recomputes_price_on_unit_save(self):
		"""Development Project.price_from/price_to are cached columns kept in
		sync by Property Unit.on_update() -> Project Product.recompute_price()
		-> Development Project.recompute_price(). This is the same path the
		Phase 0 plan's acceptance list calls "price-from always equals the
		cheapest available unit" -- verified here through the live field,
		not just the service function."""
		suffix, project, product = self._new_project_and_product()
		make_unit(project.name, product.name, f"{suffix}-a", status="Available", list_price=3_000_000)

		project.reload()
		self.assertEqual(frappe.utils.flt(project.price_from), 3_000_000)

		unit_b = make_unit(
			project.name, product.name, f"{suffix}-b", status="Available", list_price=1_500_000
		)
		project.reload()
		self.assertEqual(frappe.utils.flt(project.price_from), 1_500_000)

		# Selling the cheaper unit should push price_from back up.
		from prime_estate.services import unit_status

		unit_status.transition(unit_b.name, "Held")
		unit_status.transition(unit_b.name, "Reserved")
		unit_status.transition(unit_b.name, "Booked")
		unit_status.transition(unit_b.name, "Agreement Signed")
		project.reload()
		self.assertEqual(frappe.utils.flt(project.price_from), 3_000_000)
