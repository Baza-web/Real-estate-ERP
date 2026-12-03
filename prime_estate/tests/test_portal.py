"""docs/BUYER_PORTAL_PLAN.md's test plan: Sales Order double-sell guard,
grant_portal_access idempotency, and my_units()'s curated-payload
discipline (mirrors test_internal_notes_are_never_in_the_public_payload for
services.explorer).
"""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import portal
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_sales_order(customer: str, unit, contact_email: str, amount: float = 1000000, *, submit=True):
	item_code = portal._get_or_create_item_for_product(unit.project_product)
	so = frappe.new_doc("Sales Order")
	so.company = ensure_test_company()
	so.customer = customer
	so.contact_email = contact_email
	so.transaction_date = frappe.utils.getdate()
	so.delivery_date = frappe.utils.add_months(so.transaction_date, 1)
	so.currency = "LKR"
	so.selling_price_list = "Standard Selling"
	so.price_list_currency = "LKR"
	so.plc_conversion_rate = 1
	so.property_unit = unit.name
	so.append("items", {"item_code": item_code, "qty": 1, "rate": amount})
	so.append(
		"payment_schedule",
		{
			"due_date": so.transaction_date,
			"description": "Down Payment",
			"invoice_portion": 30,
			"payment_amount": amount * 0.3,
			"base_payment_amount": amount * 0.3,
			"paid_amount": amount * 0.3,
			"outstanding": 0,
		},
	)
	so.append(
		"payment_schedule",
		{
			"due_date": frappe.utils.add_months(so.transaction_date, 1),
			"description": "Balance",
			"invoice_portion": 70,
			"payment_amount": amount * 0.7,
			"base_payment_amount": amount * 0.7,
			"paid_amount": 0,
			"outstanding": amount * 0.7,
		},
	)
	so.insert(ignore_permissions=True)
	if submit:
		so.submit()
	return so


class TestValidateSalesOrder(IntegrationTestCase):
	def test_rejects_a_second_non_cancelled_order_on_the_same_unit_but_allows_one_after_cancellation(self):
		ensure_test_company()
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		unit = make_unit(project.name, product.name, suffix)
		customer = _make_customer(suffix)

		so1 = _make_sales_order(customer.name, unit, "buyer1@example.com")

		with self.assertRaises(frappe.ValidationError):
			_make_sales_order(customer.name, unit, "buyer1@example.com")

		so1.cancel()

		# A cancelled order no longer blocks the unit.
		so2 = _make_sales_order(customer.name, unit, "buyer1@example.com")
		self.assertEqual(so2.property_unit, unit.name)


class TestGrantPortalAccess(IntegrationTestCase):
	def test_is_idempotent_and_grants_the_customer_role(self):
		ensure_test_company()
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		unit = make_unit(project.name, product.name, suffix)
		customer = _make_customer(suffix)
		email = f"buyer.{suffix}@example.com"
		so = _make_sales_order(customer.name, unit, email)

		self.addCleanup(frappe.set_user, "Administrator")

		result = portal.grant_portal_access(so.name)
		self.assertEqual(result["user"], email)
		self.assertFalse(result["already_granted"])
		self.assertTrue(frappe.db.exists("User", email))
		self.assertTrue(frappe.db.exists("Contact", {"email_id": email}))

		customer.reload()
		self.assertEqual(len([r for r in customer.portal_users if r.user == email]), 1)
		self.assertIn("Customer", frappe.get_roles(email))

		result_again = portal.grant_portal_access(so.name)
		self.assertTrue(result_again["already_granted"])
		customer.reload()
		self.assertEqual(len([r for r in customer.portal_users if r.user == email]), 1)


class TestMyUnits(IntegrationTestCase):
	def test_returns_only_this_buyers_own_units_with_a_curated_payload(self):
		ensure_test_company()
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)

		unit_a = make_unit(project.name, product.name, f"{suffix}-a", status="Agreement Signed")
		unit_b = make_unit(project.name, product.name, f"{suffix}-b", status="Agreement Signed")

		buyer_a = _make_customer(f"{suffix}-a")
		buyer_b = _make_customer(f"{suffix}-b")

		email_a = f"buyer.a.{suffix}@example.com"
		email_b = f"buyer.b.{suffix}@example.com"

		so_a = _make_sales_order(buyer_a.name, unit_a, email_a, amount=2000000)
		_make_sales_order(buyer_b.name, unit_b, email_b, amount=5000000)

		self.addCleanup(frappe.set_user, "Administrator")
		portal.grant_portal_access(so_a.name)

		units = portal.my_units(email_a)

		self.assertEqual(len(units), 1)
		only_unit = units[0]
		self.assertEqual(only_unit["unit_code"], unit_a.name)
		self.assertEqual(set(only_unit.keys()), {"sales_order", "unit_code", "project_name", "project_slug", "status", "payment"})
		self.assertEqual(only_unit["payment"]["total"], 2000000)
		self.assertEqual(only_unit["payment"]["paid"], 600000)
		self.assertEqual(only_unit["payment"]["outstanding"], 1400000)

		# Never buyer B's unit.
		self.assertNotIn(unit_b.name, [u["unit_code"] for u in units])

	def test_returns_nothing_for_a_guest(self):
		self.assertEqual(portal.my_units("Guest"), [])
