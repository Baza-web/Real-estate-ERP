import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import unit_status
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestUnitStatus(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix, status="Available")

	def test_valid_transition_updates_status(self):
		unit_status.transition(self.unit.name, "Booked")
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Booked")

	def test_invalid_status_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			unit_status.transition(self.unit.name, "Not A Real Status")
		# ...and the unit must be left untouched.
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_transition_recomputes_parent_totals(self):
		self.product.reload()
		self.assertEqual(self.product.available_units, 1)

		unit_status.transition(self.unit.name, "Sold")

		self.product.reload()
		self.assertEqual(self.product.available_units, 0)
