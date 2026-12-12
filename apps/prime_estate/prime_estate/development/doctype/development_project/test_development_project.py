import frappe
from frappe.tests import IntegrationTestCase


def make_development_project(**kwargs):
	if not frappe.db.exists("Company", "_Test Company"):
		frappe.get_doc(
			{"doctype": "Company", "company_name": "_Test Company", "default_currency": "LKR"}
		).insert(ignore_permissions=True, ignore_if_duplicate=True)

	name = kwargs.pop("project_name", None) or f"Test Project {frappe.generate_hash(length=6)}"
	values = {
		"doctype": "Development Project",
		"project_name": name,
		"company": "_Test Company",
		"project_type": "Apartment",
	}
	values.update(kwargs)
	return frappe.get_doc(values).insert()


class TestDevelopmentProject(IntegrationTestCase):
	def test_slug_and_route_are_derived(self):
		project = make_development_project(project_name="Riverside Towers")
		self.assertEqual(project.slug, "riverside-towers")
		self.assertEqual(project.route, "projects/riverside-towers")

	def test_erpnext_project_is_created_automatically(self):
		project = make_development_project()
		self.assertTrue(project.erpnext_project)
		self.assertTrue(frappe.db.exists("Project", project.erpnext_project))

	def test_price_rollup_from_products(self):
		from prime_estate.development.doctype.project_product.test_project_product import (
			make_project_product,
			make_unit,
		)

		project = make_development_project()
		cheap_product = make_project_product(project, product_name="Studio", product_code="STU")
		make_unit(cheap_product, status="Available", list_price=8_000_000)

		pricey_product = make_project_product(project, product_name="Penthouse", product_code="PEN")
		make_unit(pricey_product, status="Available", list_price=60_000_000)

		cheap_product.reload()
		pricey_product.reload()
		project.save()  # triggers _recompute_commercials via validate()

		self.assertEqual(project.price_from, 8_000_000)
		self.assertEqual(project.price_to, 60_000_000)
