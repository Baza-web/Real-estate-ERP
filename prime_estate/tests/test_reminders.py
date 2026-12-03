"""docs/PHASE2_PLAN.md 2e's test plan: T-7/T-1/Due/T+7/T+30 payment
reminders for a submitted Sale Contract's still-outstanding Payment
Schedule rows."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import invoicing, reminders
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_customer(suffix: str, **kwargs):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Reminder Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_payment_plan(suffix: str, **kwargs):
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = f"Test Reminder Plan {suffix}"
	doc.plan_type = "Custom"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_single_instalment_plan(suffix: str):
	terms = frappe.new_doc("Payment Terms Template")
	terms.template_name = f"Test Reminder Terms {suffix}"
	terms.append(
		"terms",
		{
			"description": "Full Payment",
			"invoice_portion": 100,
			"due_date_based_on": "Day(s) after invoice date",
			"credit_days": 0,
		},
	)
	terms.insert(ignore_permissions=True)
	return _make_payment_plan(suffix, payment_terms_template=terms.name)


def _make_sale_contract(unit, customer: str, payment_plan_template_name: str, agreed_price: float, **kwargs):
	doc = frappe.new_doc("Sale Contract")
	doc.unit = unit.name
	doc.customer = customer
	doc.agreed_price = agreed_price
	doc.payment_plan_template = payment_plan_template_name
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


class TestSendDueReminders(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix, email_id=f"reminder-{self.suffix}@example.com")
		self.plan = _make_single_instalment_plan(self.suffix)

	def _contract_with_due_date(self, due_date):
		# contract_date drives the single Payment Term's due_date 1:1 here
		# (0 credit days, due on the invoice/contract date).
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 1000000, contract_date=due_date)
		contract.submit()
		return contract

	def _entries_for(self, result, contract_name):
		return [e for e in result["sent"] + result["failed"] if e["sale_contract"] == contract_name]

	def test_t_minus_7_fires_exactly_7_days_before_due(self):
		contract = self._contract_with_due_date(add_days(getdate(), 7))
		result = reminders.send_due_reminders()
		entries = self._entries_for(result, contract.name)
		self.assertEqual({e["offset"] for e in entries}, {"T-7"})
		self.assertEqual({e["channel"] for e in entries}, set(reminders.ENABLED_CHANNELS))

	def test_due_fires_on_the_due_date_itself(self):
		contract = self._contract_with_due_date(getdate())
		result = reminders.send_due_reminders()
		entries = self._entries_for(result, contract.name)
		self.assertEqual({e["offset"] for e in entries}, {"Due"})

	def test_t_plus_30_fires_when_30_days_overdue(self):
		contract = self._contract_with_due_date(add_days(getdate(), -30))
		result = reminders.send_due_reminders()
		entries = self._entries_for(result, contract.name)
		self.assertEqual({e["offset"] for e in entries}, {"T+30"})

	def test_a_due_date_with_no_matching_checkpoint_fires_nothing(self):
		contract = self._contract_with_due_date(add_days(getdate(), 3))
		result = reminders.send_due_reminders()
		entries = self._entries_for(result, contract.name)
		self.assertEqual(entries, [])

	def test_the_in_app_channel_always_succeeds_and_is_logged(self):
		contract = self._contract_with_due_date(getdate())
		reminders.send_due_reminders()

		row_name = contract.schedule[0].name
		log = frappe.get_doc(
			"Payment Reminder Log", {"schedule_row": row_name, "offset": "Due", "channel": "In-App"}
		)
		self.assertEqual(log.status, "Sent")
		self.assertEqual(log.recipient, contract.owner)
		self.assertTrue(
			frappe.db.exists(
				"Notification Log", {"document_type": "Sale Contract", "document_name": contract.name}
			)
		)

	def test_the_same_checkpoint_is_never_sent_twice(self):
		contract = self._contract_with_due_date(getdate())
		first = reminders.send_due_reminders()
		second = reminders.send_due_reminders()

		self.assertEqual(len(self._entries_for(first, contract.name)), len(reminders.ENABLED_CHANNELS))
		self.assertEqual(self._entries_for(second, contract.name), [])

		row_name = contract.schedule[0].name
		count = frappe.db.count(
			"Payment Reminder Log", {"schedule_row": row_name, "offset": "Due", "channel": "In-App"}
		)
		self.assertEqual(count, 1)

	def test_a_fully_paid_row_is_never_reminded(self):
		contract = self._contract_with_due_date(getdate())
		invoicing.generate_due_invoices(lead_days=0)
		contract.reload()
		invoice = frappe.get_doc("Sales Invoice", contract.schedule[0].sales_invoice)
		invoicing.record_payment(contract.name, invoice.grand_total, mode_of_payment="Cash")

		result = reminders.send_due_reminders()
		entries = self._entries_for(result, contract.name)
		self.assertEqual(entries, [])

	def test_a_customer_with_no_contact_email_logs_the_email_channel_as_failed(self):
		customer = _make_customer(f"{self.suffix}-noemail")
		unit2 = make_unit(self.project.name, self.product.name, f"{self.suffix}-2")
		contract = _make_sale_contract(unit2, customer.name, self.plan.name, 1000000, contract_date=getdate())
		contract.submit()

		result = reminders.send_due_reminders()
		entries = self._entries_for(result, contract.name)
		email_entries = [e for e in result["failed"] if e["sale_contract"] == contract.name and e["channel"] == "Email"]
		self.assertEqual(len(email_entries), 1)
		# The In-App channel has no such dependency and still goes through.
		in_app_sent = [e for e in result["sent"] if e["sale_contract"] == contract.name and e["channel"] == "In-App"]
		self.assertEqual(len(in_app_sent), 1)
		self.assertTrue(entries)
