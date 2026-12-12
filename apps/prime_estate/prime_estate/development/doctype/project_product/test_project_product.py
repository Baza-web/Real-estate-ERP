import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.development.doctype.development_project.test_development_project import (
	make_development_project,
)


def make_project_product(project, **kwargs):
	values = {
		"doctype": "Project Product",
		"project": project.name,
		"product_name": "2 Bedroom",
		"product_code": frappe.generate_hash(length=6),
		"category": "Apartment",
	}
	values.update(kwargs)
	return frappe.get_doc(values).insert()


def make_unit(product, status="Available", list_price=10_000_000):
	return frappe.get_doc(
		{
			"doctype": "Property Unit",
			"project": product.project,
			"project_product": product.name,
			"unit_code": frappe.generate_hash(length=8),
			"status": status,
			"list_price": list_price,
		}
	).insert()


class TestProjectProduct(IntegrationTestCase):
	def test_price_from_equals_cheapest_available_unit(self):
		project = make_development_project()
		product = make_project_product(project)

		make_unit(product, status="Available", list_price=25_000_000)
		cheapest = make_unit(product, status="Available", list_price=18_000_000)
		make_unit(product, status="Booked", list_price=12_000_000)  # not Available, must be ignored

		product.reload()
		self.assertEqual(product.price_from, cheapest.list_price)
		self.assertEqual(product.price_to, 25_000_000)

	def test_available_units_live_count(self):
		project = make_development_project()
		product = make_project_product(project)

		make_unit(product, status="Available")
		make_unit(product, status="Available")
		booked = make_unit(product, status="Booked")

		product.reload()
		self.assertEqual(product.total_units, 3)
		self.assertEqual(product.available_units, 2)

		booked.status = "Available"
		booked.save()
		product.reload()
		self.assertEqual(product.available_units, 3)

	def test_price_falls_back_to_all_units_when_none_available(self):
		project = make_development_project()
		product = make_project_product(project)
		make_unit(product, status="Booked", list_price=9_000_000)

		product.reload()
		self.assertEqual(product.available_units, 0)
		self.assertEqual(product.price_from, 9_000_000)
