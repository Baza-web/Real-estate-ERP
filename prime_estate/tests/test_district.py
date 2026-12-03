import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.tests import ensure_test_company, make_project


class TestDistrict(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def test_all_25_standard_districts_exist(self):
		self.assertEqual(frappe.db.count("District"), 25)

	def test_development_project_district_is_a_real_link(self):
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix, district="Kandy")
		self.assertEqual(frappe.get_meta("Development Project").get_field("district").fieldtype, "Link")
		self.assertEqual(frappe.get_meta("Development Project").get_field("district").options, "District")
		project.reload()
		self.assertEqual(project.district, "Kandy")
		self.assertEqual(frappe.db.get_value("District", "Kandy", "province"), "Central")
