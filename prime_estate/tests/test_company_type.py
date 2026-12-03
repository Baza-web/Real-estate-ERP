import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.tests import ensure_test_company


class TestCompanyType(IntegrationTestCase):
	def test_company_has_a_company_type_field(self):
		company = ensure_test_company()
		field = frappe.get_meta("Company").get_field("company_type")
		self.assertIsNotNone(field)
		self.assertEqual(field.fieldtype, "Select")
		self.assertIn("Apartments PLC", field.options)

		frappe.db.set_value("Company", company, "company_type", "Apartments PLC")
		self.assertEqual(frappe.db.get_value("Company", company, "company_type"), "Apartments PLC")
