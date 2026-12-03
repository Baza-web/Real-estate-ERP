"""docs/PHASE2_PLAN.md 2d's test plan: turning a submitted Sale Contract's
Payment Schedule rows into real Sales Invoices as they come due, and
allocating a recorded payment across those invoices oldest-due-first."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, getdate

from prime_estate.demo import COMPANY
from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import invoicing
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Invoicing Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_payment_plan(suffix: str, **kwargs):
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = f"Test Invoicing Plan {suffix}"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_generated_payment_plan(suffix: str, *, down_payment_percent=20, tenure_months=2):
	plan = _make_payment_plan(
		suffix,
		plan_type="Down-payment + Monthly",
		down_payment_percent=down_payment_percent,
		tenure_months=tenure_months,
	)
	payment_plan_template.generate_schedule(plan.name)
	plan.reload()
	return plan


def _make_milestone_payment_plan(suffix: str):
	terms = frappe.new_doc("Payment Terms Template")
	terms.template_name = f"Test Invoicing Milestone Terms {suffix}"
	terms.append(
		"terms",
		{
			"description": "On Foundation Complete",
			"invoice_portion": 100,
			"due_date_based_on": "Day(s) after invoice date",
			"credit_days": 0,
		},
	)
	terms.insert(ignore_permissions=True)
	return _make_payment_plan(
		suffix, plan_type="Construction-milestone-linked", payment_terms_template=terms.name
	)


def _make_sale_contract(unit, customer: str, payment_plan_template_name: str, agreed_price: float, **kwargs):
	doc = frappe.new_doc("Sale Contract")
	doc.unit = unit.name
	doc.customer = customer
	doc.agreed_price = agreed_price
	doc.payment_plan_template = payment_plan_template_name
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


class TestGenerateDueInvoices(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)

	def test_a_row_due_today_is_invoiced(self):
		plan = _make_generated_payment_plan(self.suffix)
		contract = _make_sale_contract(self.unit, self.customer.name, plan.name, 2000000)
		contract.submit()

		result = invoicing.generate_due_invoices()
		# generate_due_invoices() runs over every submitted Sale Contract in
		# the site, not just this test's own -- IntegrationTestCase doesn't
		# roll back accounting submissions between separate test runs (GL
		# posting commits internally), so assert on this contract's own
		# entry, not on the full result being exactly one item.
		created_here = [c for c in result["created"] if c["sale_contract"] == contract.name]
		self.assertEqual(len(created_here), 1)

		contract.reload()
		down_payment_row = contract.schedule[0]
		self.assertTrue(down_payment_row.sales_invoice)

		invoice = frappe.get_doc("Sales Invoice", down_payment_row.sales_invoice)
		self.assertEqual(invoice.customer, self.customer.name)
		self.assertEqual(invoice.sale_contract, contract.name)
		self.assertAlmostEqual(flt(invoice.grand_total), flt(down_payment_row.payment_amount), places=2)

		liability_account = frappe.db.get_value("Company", COMPANY, "contract_liability_account")
		self.assertTrue(liability_account)
		self.assertEqual(invoice.items[0].income_account, liability_account)

	def test_a_row_outside_the_lead_window_is_left_alone(self):
		plan = _make_generated_payment_plan(self.suffix)
		future_date = add_days(getdate(), 30)
		contract = _make_sale_contract(
			self.unit, self.customer.name, plan.name, 2000000, contract_date=future_date
		)
		contract.submit()

		result = invoicing.generate_due_invoices(lead_days=7)
		created_here = [c for c in result["created"] if c["sale_contract"] == contract.name]
		self.assertEqual(created_here, [])

		contract.reload()
		self.assertFalse(contract.schedule[0].sales_invoice)

	def test_a_milestone_linked_plan_is_skipped_not_invoiced(self):
		plan = _make_milestone_payment_plan(self.suffix)
		contract = _make_sale_contract(self.unit, self.customer.name, plan.name, 2000000)
		contract.submit()

		result = invoicing.generate_due_invoices()
		self.assertIn(contract.name, result["skipped_milestone"])
		created_here = [c for c in result["created"] if c["sale_contract"] == contract.name]
		self.assertEqual(created_here, [])

		contract.reload()
		self.assertFalse(contract.schedule[0].sales_invoice)

	def test_an_already_invoiced_row_is_never_invoiced_twice(self):
		plan = _make_generated_payment_plan(self.suffix)
		contract = _make_sale_contract(self.unit, self.customer.name, plan.name, 2000000)
		contract.submit()

		first = invoicing.generate_due_invoices()
		second = invoicing.generate_due_invoices()

		first_here = [c for c in first["created"] if c["sale_contract"] == contract.name]
		second_here = [c for c in second["created"] if c["sale_contract"] == contract.name]
		self.assertEqual(len(first_here), 1)
		self.assertEqual(second_here, [])


class TestRecordPayment(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		# 20% down, 2 monthly instalments -- all three rows land within 90
		# days of today, so one generous lead_days invoices every row without
		# depending on exact today-relative due-date arithmetic.
		self.plan = _make_generated_payment_plan(self.suffix, down_payment_percent=20, tenure_months=2)
		self.contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		self.contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		self.contract.reload()
		self.invoices = [
			frappe.get_doc("Sales Invoice", row.sales_invoice) for row in self.contract.schedule
		]

	def test_payment_allocates_oldest_invoice_first_with_a_partial_remainder(self):
		first, second = self.invoices[0], self.invoices[1]
		amount = flt(first.grand_total) + flt(second.grand_total) / 2
		invoicing.record_payment(self.contract.name, amount, mode_of_payment="Cash")

		first.reload()
		second.reload()
		self.assertAlmostEqual(flt(first.outstanding_amount), 0, places=2)
		self.assertAlmostEqual(
			flt(second.outstanding_amount), flt(second.grand_total) / 2, places=2
		)

		self.contract.reload()
		rows_by_invoice = {row.sales_invoice: row for row in self.contract.schedule}
		self.assertAlmostEqual(
			flt(rows_by_invoice[first.name].paid_amount), flt(first.grand_total), places=2
		)
		self.assertAlmostEqual(
			flt(rows_by_invoice[second.name].paid_amount), flt(second.grand_total) / 2, places=2
		)

	def test_cancelling_the_payment_entry_reverts_the_schedule_row(self):
		first = self.invoices[0]
		pe_name = invoicing.record_payment(self.contract.name, flt(first.grand_total), mode_of_payment="Cash")

		self.contract.reload()
		row = next(r for r in self.contract.schedule if r.sales_invoice == first.name)
		self.assertAlmostEqual(flt(row.paid_amount), flt(first.grand_total), places=2)

		frappe.get_doc("Payment Entry", pe_name).cancel()

		self.contract.reload()
		row = next(r for r in self.contract.schedule if r.sales_invoice == first.name)
		self.assertAlmostEqual(flt(row.paid_amount), 0, places=2)
		self.assertAlmostEqual(flt(row.outstanding), flt(row.payment_amount), places=2)

	def test_cancelling_the_invoice_directly_frees_its_schedule_row_for_reinvoicing(self):
		first = self.invoices[0]
		first.cancel()

		self.contract.reload()
		row = next(r for r in self.contract.schedule if r.due_date == first.due_date)
		self.assertFalse(row.sales_invoice)
		self.assertAlmostEqual(flt(row.outstanding), flt(row.payment_amount), places=2)

		result = invoicing.generate_due_invoices(lead_days=120)
		freed_rows = [c for c in result["created"] if c["sale_contract"] == self.contract.name]
		self.assertEqual(len(freed_rows), 1)

	def test_record_payment_rejects_a_contract_with_nothing_outstanding(self):
		for invoice in self.invoices:
			invoicing.record_payment(self.contract.name, flt(invoice.grand_total), mode_of_payment="Cash")

		with self.assertRaises(frappe.ValidationError):
			invoicing.record_payment(self.contract.name, 100, mode_of_payment="Cash")
