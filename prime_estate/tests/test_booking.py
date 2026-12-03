"""docs/PHASE2_PLAN.md 2b's test plan: Payment Plan Template's generated
schedules always sum to exactly 100%, Site Visit's project/unit guard, and
Unit Booking's KYC + booking-fee + unit-status-chaining flow end to end.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import booking
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_payment_plan(suffix: str, **kwargs):
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = f"Test Plan {suffix}"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_booking(unit, customer: str, *, booking_fee_amount: float = 100000, **kyc):
	doc = frappe.new_doc("Unit Booking")
	doc.unit = unit.name
	doc.customer = customer
	doc.booking_fee_amount = booking_fee_amount
	doc.kyc_full_name = kyc.get("full_name", "Test Buyer")
	doc.kyc_nic_or_passport = kyc.get("nic_or_passport", "123456789V")
	doc.kyc_address = kyc.get("address", "1 Test Road")
	doc.kyc_document = kyc.get("document", "/files/test-kyc-placeholder.jpg")
	doc.insert(ignore_permissions=True)
	return doc


class TestGenerateSchedule(IntegrationTestCase):
	def test_down_payment_plus_monthly_sums_to_exactly_100_percent(self):
		suffix = frappe.generate_hash(length=8)
		plan = _make_payment_plan(
			suffix, plan_type="Down-payment + Monthly", down_payment_percent=25, tenure_months=7
		)

		template_name = payment_plan_template.generate_schedule(plan.name)
		plan.reload()
		self.assertEqual(plan.payment_terms_template, template_name)

		rows = frappe.get_all(
			"Payment Terms Template Detail", filters={"parent": template_name}, fields=["invoice_portion"]
		)
		self.assertEqual(len(rows), 8)  # 1 down payment + 7 instalments
		self.assertEqual(flt(sum(r.invoice_portion for r in rows), 2), 100.00)

	def test_one_percent_interest_free_balances_on_handover(self):
		suffix = frappe.generate_hash(length=8)
		plan = _make_payment_plan(
			suffix, plan_type="1% Monthly Interest-free", down_payment_percent=10, tenure_months=10
		)

		template_name = payment_plan_template.generate_schedule(plan.name)

		rows = frappe.get_all(
			"Payment Terms Template Detail",
			filters={"parent": template_name},
			fields=["invoice_portion"],
			order_by="idx",
		)
		self.assertEqual(len(rows), 12)  # 1 down payment + 10 instalments + 1 balance
		self.assertEqual(flt(rows[-1].invoice_portion, 2), 80.00)  # 100 - 10 - 10*1
		self.assertEqual(flt(sum(r.invoice_portion for r in rows), 2), 100.00)

	def test_regenerating_replaces_the_existing_rows_instead_of_appending(self):
		suffix = frappe.generate_hash(length=8)
		plan = _make_payment_plan(
			suffix, plan_type="Down-payment + Monthly", down_payment_percent=20, tenure_months=4
		)
		template_name = payment_plan_template.generate_schedule(plan.name)
		payment_plan_template.generate_schedule(plan.name)

		rows = frappe.get_all("Payment Terms Template Detail", filters={"parent": template_name})
		self.assertEqual(len(rows), 5)  # still 1 + 4, not 10

	def test_non_generated_plan_type_requires_an_existing_payment_terms_template(self):
		suffix = frappe.generate_hash(length=8)
		with self.assertRaises(frappe.ValidationError):
			_make_payment_plan(suffix, plan_type="Custom")


class TestSiteVisit(IntegrationTestCase):
	def test_rejects_a_unit_from_a_different_project(self):
		ensure_test_company()
		suffix = frappe.generate_hash(length=8)
		project_a = make_project(f"{suffix}-a")
		project_b = make_project(f"{suffix}-b")
		product_b = make_product(project_b.name, suffix)
		unit_b = make_unit(project_b.name, product_b.name, suffix)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Site Visit",
					"prospect_name": "Test Prospect",
					"project": project_a.name,
					"unit": unit_b.name,
					"scheduled_on": frappe.utils.now_datetime(),
				}
			).insert(ignore_permissions=True)


class TestUnitBookingFlow(IntegrationTestCase):
	def _setup_unit(self, suffix: str, **unit_kwargs):
		ensure_test_company()
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		return make_unit(project.name, product.name, suffix, **unit_kwargs)

	def test_submit_for_kyc_reserves_the_unit_and_verifies_kyc(self):
		suffix = frappe.generate_hash(length=8)
		unit = self._setup_unit(suffix)
		customer = _make_customer(suffix)
		doc = _make_booking(unit, customer.name)

		booking.submit_for_kyc(doc.name)

		doc.reload()
		self.assertEqual(doc.status, "KYC Pending")
		self.assertEqual(doc.kyc_verified, 1)
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Reserved")

	def test_submit_for_kyc_requires_every_kyc_field(self):
		suffix = frappe.generate_hash(length=8)
		unit = self._setup_unit(suffix)
		customer = _make_customer(suffix)
		doc = _make_booking(unit, customer.name)
		frappe.db.set_value("Unit Booking", doc.name, "kyc_address", "")

		with self.assertRaises(frappe.ValidationError):
			booking.submit_for_kyc(doc.name)

	def test_record_booking_fee_creates_a_submitted_advance_payment_entry_once(self):
		suffix = frappe.generate_hash(length=8)
		unit = self._setup_unit(suffix)
		customer = _make_customer(suffix)
		doc = _make_booking(unit, customer.name, booking_fee_amount=250000)

		payment_entry_name = booking.record_booking_fee(doc.name, mode_of_payment="Cash")

		doc.reload()
		self.assertEqual(doc.booking_fee_payment_entry, payment_entry_name)
		pe = frappe.get_doc("Payment Entry", payment_entry_name)
		self.assertEqual(pe.docstatus, 1)
		self.assertEqual(pe.payment_type, "Receive")
		self.assertEqual(pe.party, customer.name)
		self.assertEqual(flt(pe.paid_amount), 250000)

		with self.assertRaises(frappe.ValidationError):
			booking.record_booking_fee(doc.name)

	def test_confirm_booking_requires_kyc_and_fee_then_books_the_unit(self):
		suffix = frappe.generate_hash(length=8)
		unit = self._setup_unit(suffix)
		customer = _make_customer(suffix)
		doc = _make_booking(unit, customer.name)

		with self.assertRaises(frappe.ValidationError):
			booking.confirm_booking(doc.name)

		booking.submit_for_kyc(doc.name)
		booking.record_booking_fee(doc.name)
		booking.confirm_booking(doc.name)

		doc.reload()
		self.assertEqual(doc.status, "Booked")
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Booked")

	def test_cancel_booking_releases_a_reserved_unit_back_to_available(self):
		suffix = frappe.generate_hash(length=8)
		unit = self._setup_unit(suffix)
		customer = _make_customer(suffix)
		doc = _make_booking(unit, customer.name)

		booking.submit_for_kyc(doc.name)
		booking.cancel_booking(doc.name, reason="Buyer withdrew")

		doc.reload()
		self.assertEqual(doc.status, "Cancelled")
		self.assertIn("Buyer withdrew", doc.notes)
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Available")

	def test_cancel_booking_leaves_an_untouched_unit_alone(self):
		suffix = frappe.generate_hash(length=8)
		unit = self._setup_unit(suffix)
		customer = _make_customer(suffix)
		doc = _make_booking(unit, customer.name)

		# Never submitted for KYC, so this booking never touched the unit's status.
		booking.cancel_booking(doc.name)

		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Available")
