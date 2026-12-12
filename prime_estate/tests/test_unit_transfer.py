"""docs/PHASE8_PLAN.md 8c's test plan: transfer moves unit_status correctly
on both units, carries an already-invoiced schedule row unchanged,
regenerates only the unpaid tail, and the Revenue Contract's own
building/unit fetch correctly after a cross-building transfer."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import invoicing
from prime_estate.tests import ensure_test_company, make_building, make_product, make_project, make_unit


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Transfer Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_generated_payment_plan(suffix: str, *, down_payment_percent=20, tenure_months=2):
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = f"Test Transfer Plan {suffix}"
	doc.plan_type = "Down-payment + Monthly"
	doc.down_payment_percent = down_payment_percent
	doc.tenure_months = tenure_months
	doc.insert(ignore_permissions=True)
	payment_plan_template.generate_schedule(doc.name)
	doc.reload()
	return doc


def _make_sale_contract(unit, customer: str, payment_plan_template_name: str, agreed_price: float, **kwargs):
	doc = frappe.new_doc("Sale Contract")
	doc.unit = unit.name
	doc.customer = customer
	doc.agreed_price = agreed_price
	doc.payment_plan_template = payment_plan_template_name
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_transfer(contract_name: str, to_unit: str, **kwargs):
	doc = frappe.new_doc("Unit Transfer")
	doc.sale_contract = contract_name
	doc.to_unit = to_unit
	doc.update(kwargs)
	return doc


class TestUnitTransfer(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.from_building = make_building(self.project.name, f"{self.suffix}-from")
		self.to_building = make_building(self.project.name, f"{self.suffix}-to")
		self.from_unit = make_unit(
			self.project.name, self.product.name, f"{self.suffix}-from", building=self.from_building.name
		)
		self.to_unit = make_unit(
			self.project.name, self.product.name, f"{self.suffix}-to", building=self.to_building.name
		)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def test_validate_rejects_the_same_unit(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_transfer(contract.name, self.from_unit.name)
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)

	def test_validate_rejects_a_unit_that_is_not_available(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		frappe.db.set_value("Property Unit", self.to_unit.name, "status", "Blocked")

		doc = _make_transfer(contract.name, self.to_unit.name)
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)

	def test_validate_rejects_a_new_price_below_what_is_already_invoiced(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		contract.reload()
		invoiced = sum(flt(row.payment_amount) for row in contract.schedule if row.sales_invoice)
		self.assertGreater(invoiced, 0)

		doc = _make_transfer(contract.name, self.to_unit.name, new_agreed_price=invoiced - 1)
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)

	def test_submit_moves_unit_status_on_both_units(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_transfer(contract.name, self.to_unit.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		self.assertEqual(frappe.db.get_value("Property Unit", self.from_unit.name, "status"), "Available")
		self.assertEqual(frappe.db.get_value("Property Unit", self.to_unit.name, "status"), "Agreement Signed")
		self.assertEqual(frappe.db.get_value("Sale Contract", contract.name, "unit"), self.to_unit.name)

	def test_submit_carries_an_already_invoiced_row_unchanged_and_regenerates_the_rest(self):
		# A longer tenure than the shared setUp plan so lead_days=120 only
		# invoices the earliest rows, leaving a genuine uninvoiced tail to
		# regenerate -- the shared 2-month plan invoices every row outright.
		long_plan = _make_generated_payment_plan(f"{self.suffix}-long", tenure_months=8)
		contract = _make_sale_contract(self.from_unit, self.customer.name, long_plan.name, 3000000)
		contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		contract.reload()

		invoiced_rows_before = [
			(row.sales_invoice, flt(row.payment_amount), row.due_date) for row in contract.schedule if row.sales_invoice
		]
		uninvoiced_count_before = len([row for row in contract.schedule if not row.sales_invoice])
		self.assertGreater(len(invoiced_rows_before), 0)
		self.assertGreater(uninvoiced_count_before, 0)

		doc = _make_transfer(contract.name, self.to_unit.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		contract.reload()
		invoiced_rows_after = [
			(row.sales_invoice, flt(row.payment_amount), row.due_date) for row in contract.schedule if row.sales_invoice
		]
		self.assertEqual(invoiced_rows_before, invoiced_rows_after)

		uninvoiced_rows_after = [row for row in contract.schedule if not row.sales_invoice]
		self.assertGreater(len(uninvoiced_rows_after), 0)
		invoiced_total = sum(flt(r[1]) for r in invoiced_rows_after)
		total = sum(flt(row.payment_amount) for row in contract.schedule)
		self.assertAlmostEqual(total, 3000000, places=2)
		self.assertAlmostEqual(invoiced_total + sum(flt(r.payment_amount) for r in uninvoiced_rows_after), total, places=2)

	def test_submit_with_a_new_agreed_price_regenerates_the_unpaid_tail_against_it(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		contract.reload()
		invoiced_total = sum(flt(row.payment_amount) for row in contract.schedule if row.sales_invoice)

		doc = _make_transfer(contract.name, self.to_unit.name, new_agreed_price=invoiced_total + 2000000)
		doc.insert(ignore_permissions=True)
		doc.submit()

		contract.reload()
		self.assertAlmostEqual(flt(contract.agreed_price), invoiced_total + 2000000, places=2)
		total = sum(flt(row.payment_amount) for row in contract.schedule)
		self.assertAlmostEqual(total, invoiced_total + 2000000, places=2)

	def test_submit_regenerates_nothing_when_the_new_price_exactly_matches_what_is_invoiced(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		contract.reload()
		invoiced_total = sum(flt(row.payment_amount) for row in contract.schedule if row.sales_invoice)

		doc = _make_transfer(contract.name, self.to_unit.name, new_agreed_price=invoiced_total)
		doc.insert(ignore_permissions=True)
		doc.submit()

		contract.reload()
		uninvoiced_rows_after = [row for row in contract.schedule if not row.sales_invoice]
		self.assertEqual(uninvoiced_rows_after, [])

	def test_submit_updates_the_revenue_contracts_unit_and_building(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		contract.reload()
		self.assertTrue(contract.revenue_contract)

		doc = _make_transfer(contract.name, self.to_unit.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(revenue_contract.unit, self.to_unit.name)
		self.assertEqual(revenue_contract.building, self.to_building.name)

	def test_on_cancel_is_refused(self):
		contract = _make_sale_contract(self.from_unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_transfer(contract.name, self.to_unit.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		with self.assertRaises(frappe.ValidationError):
			doc.cancel()
