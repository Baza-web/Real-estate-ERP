import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.development.doctype.development_project.test_development_project import (
	make_development_project,
)
from prime_estate.development.doctype.project_product.test_project_product import (
	make_project_product,
)


class TestPropertyUnit(IntegrationTestCase):
	def test_unit_requires_project_and_product(self):
		project = make_development_project()
		product = make_project_product(project)
		unit = frappe.get_doc(
			{
				"doctype": "Property Unit",
				"project": project.name,
				"project_product": product.name,
				"unit_code": frappe.generate_hash(length=8),
				"status": "Available",
				"list_price": 10_000_000,
			}
		).insert()
		self.assertEqual(unit.status, "Available")
