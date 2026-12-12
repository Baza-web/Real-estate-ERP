"""docs/PHASE8_PLAN.md 8b's test plan: forfeiture math (zero paid -> zero
forfeited/refundable; partial paid -> correct split; a Registered/Handed
Over unit can't be cancelled this way), and the revenue-reversal JE only
posting when there's actually something to reverse."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from prime_estate.demo import COMPANY
from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import invoicing, unit_status
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Cancellation Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_generated_payment_plan(suffix: str, *, down_payment_percent=20, tenure_months=2):
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = f"Test Cancellation Plan {suffix}"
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


def _make_cancellation(contract_name: str, **kwargs):
	doc = frappe.new_doc("Contract Cancellation")
	doc.sale_contract = contract_name
	doc.update(kwargs)
	return doc


class TestContractCancellation(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def test_zero_paid_gives_zero_forfeited_and_full_refundable(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_cancellation(contract.name)
		doc.insert(ignore_permissions=True)

		self.assertAlmostEqual(flt(doc.paid_to_date), 0, places=2)
		self.assertAlmostEqual(flt(doc.forfeited_amount), 0, places=2)
		self.assertAlmostEqual(flt(doc.refundable_amount), 0, places=2)

	def test_partial_paid_splits_by_forfeiture_percentage(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		contract.reload()
		down_payment_invoice = frappe.get_doc("Sales Invoice", contract.schedule[0].sales_invoice)
		invoicing.record_payment(contract.name, flt(down_payment_invoice.grand_total), mode_of_payment="Cash")
		contract.reload()
		paid = sum(flt(row.paid_amount) for row in contract.schedule)

		doc = _make_cancellation(contract.name, forfeiture_percentage=15)
		doc.insert(ignore_permissions=True)

		self.assertAlmostEqual(flt(doc.paid_to_date), paid, places=2)
		self.assertAlmostEqual(flt(doc.forfeited_amount), paid * 0.15, places=2)
		self.assertAlmostEqual(flt(doc.refundable_amount), paid * 0.85, places=2)

	def test_forfeiture_percentage_defaults_from_company_when_left_blank(self):
		original = frappe.db.get_value("Company", COMPANY, "default_forfeiture_percentage")
		frappe.db.set_value("Company", COMPANY, "default_forfeiture_percentage", 25)
		self.addCleanup(lambda: frappe.db.set_value("Company", COMPANY, "default_forfeiture_percentage", original))

		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_cancellation(contract.name)
		doc.insert(ignore_permissions=True)

		self.assertAlmostEqual(flt(doc.forfeiture_percentage), 25, places=2)

	def test_a_registered_unit_cannot_be_cancelled_this_way(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		unit_status.transition(
			self.unit.name, "Registered", reference_doctype="Sale Contract", reference_name=contract.name
		)

		doc = _make_cancellation(contract.name)
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)

	def test_submit_with_nothing_paid_skips_the_journal_entry_but_still_releases_the_unit(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_cancellation(contract.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		self.assertFalse(doc.cancellation_journal_entry)
		self.assertFalse(doc.revenue_reversal_journal_entry)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")
		self.assertEqual(frappe.db.get_value("Sale Contract", contract.name, "docstatus"), 2)

	def test_submit_with_a_partial_payment_posts_a_balanced_journal_entry(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		invoicing.generate_due_invoices(lead_days=120)
		contract.reload()
		down_payment_invoice = frappe.get_doc("Sales Invoice", contract.schedule[0].sales_invoice)
		invoicing.record_payment(contract.name, flt(down_payment_invoice.grand_total), mode_of_payment="Cash")

		doc = _make_cancellation(contract.name, forfeiture_percentage=10)
		doc.insert(ignore_permissions=True)
		doc.submit()

		self.assertTrue(doc.cancellation_journal_entry)
		je = frappe.get_doc("Journal Entry", doc.cancellation_journal_entry)
		total_debit = sum(flt(row.debit_in_account_currency) for row in je.accounts)
		total_credit = sum(flt(row.credit_in_account_currency) for row in je.accounts)
		self.assertAlmostEqual(total_debit, total_credit, places=2)
		self.assertAlmostEqual(total_debit, flt(doc.paid_to_date), places=2)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_submit_skips_the_revenue_reversal_when_nothing_was_recognised_yet(self):
		"""The common case -- a contract whose Revenue Run never touched it
		(no Revenue Run demo data runs against a freshly-created test unit)
		has nothing to reverse."""
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_cancellation(contract.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		self.assertFalse(doc.revenue_reversal_journal_entry)

	def test_submit_reverses_already_recognised_revenue(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()
		contract.reload()
		frappe.db.set_value(
			"Revenue Contract",
			contract.revenue_contract,
			{"cumulative_revenue_recognized": 1000000, "cumulative_cost_of_sales_recognized": 600000},
		)

		doc = _make_cancellation(contract.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		self.assertTrue(doc.revenue_reversal_journal_entry)
		je = frappe.get_doc("Journal Entry", doc.revenue_reversal_journal_entry)
		total_debit = sum(flt(row.debit_in_account_currency) for row in je.accounts)
		total_credit = sum(flt(row.credit_in_account_currency) for row in je.accounts)
		self.assertAlmostEqual(total_debit, total_credit, places=2)

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(flt(revenue_contract.cumulative_revenue_recognized), 0.0)
		self.assertEqual(flt(revenue_contract.cumulative_cost_of_sales_recognized), 0.0)

	def test_on_cancel_is_refused(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 3000000)
		contract.submit()

		doc = _make_cancellation(contract.name)
		doc.insert(ignore_permissions=True)
		doc.submit()

		with self.assertRaises(frappe.ValidationError):
			doc.cancel()
