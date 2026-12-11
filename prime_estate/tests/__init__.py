"""Shared test helpers for Phase 0.

Frappe's IntegrationTestCase only rolls the DB back once per *class*, not per
test method, so every helper here takes a caller-supplied unique suffix
(frappe.generate_hash) rather than a fixed name -- otherwise two test methods
in the same class would collide on the same Development Project/Product.
"""

import frappe

from prime_estate.demo import COMPANY, _ensure_company


def ensure_test_company() -> str:
	_ensure_company()
	return COMPANY


def make_project(suffix: str, **kwargs):
	from prime_estate.demo import COMPANY

	doc = frappe.new_doc("Development Project")
	doc.slug = f"test-project-{suffix}"
	doc.project_name = f"Test Project {suffix}"
	doc.company = COMPANY
	doc.project_type = "Apartment"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def make_product(project: str, suffix: str, **kwargs):
	doc = frappe.new_doc("Project Product")
	doc.product_code = f"TEST-PRODUCT-{suffix}"
	doc.project = project
	doc.product_name = f"Test Product {suffix}"
	doc.category = "Apartment"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def make_unit(project: str, project_product: str, suffix: str, **kwargs):
	doc = frappe.new_doc("Property Unit")
	doc.unit_code = f"TEST-UNIT-{suffix}"
	doc.project = project
	doc.project_product = project_product
	doc.status = kwargs.pop("status", "Available")
	doc.active = kwargs.pop("active", 1)
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def make_building(project: str, suffix: str, **kwargs):
	doc = frappe.new_doc("Building")
	doc.project = project
	doc.building_name = f"Test Building {suffix}"
	doc.building_type = kwargs.pop("building_type", "Tower")
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def make_gallery_item(project: str, suffix: str, **kwargs):
	doc = frappe.new_doc("Gallery Item")
	doc.project = project
	doc.media_type = kwargs.pop("media_type", "Photo")
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc
