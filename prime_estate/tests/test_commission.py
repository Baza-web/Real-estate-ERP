"""docs/PHASE6_PLAN.md 6b's test plan: a Commission Entry is only ever
created when the contract's own Unit Booking names a channel partner, its
commission terms are snapshotted at that moment rather than re-read live
off Channel Partner, status only moves through approve()/mark_paid()/
void_for_contract() (never a bare field edit), and cancelling a Sale
Contract voids a Pending/Approved entry but never one already Paid.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from prime_estate.services import commission
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit
from prime_estate.tests.test_sale_contract import (
	_make_customer,
	_make_generated_payment_plan,
	_make_sale_contract,
)


def _make_channel_partner(suffix: str, **kwargs):
	doc = frappe.new_doc("Channel Partner")
	doc.partner_name = f"Test Partner {suffix}"
	doc.partner_type = "Individual Agent"
	doc.commission_type = kwargs.pop("commission_type", "Percentage")
	doc.commission_rate = kwargs.pop("commission_rate", 2.0)
	doc.commission_amount = kwargs.pop("commission_amount", 0)
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_booking(unit, customer: str, *, channel_partner=None, booking_fee_amount: float = 100000):
	doc = frappe.new_doc("Unit Booking")
	doc.unit = unit.name
	doc.customer = customer
	doc.booking_fee_amount = booking_fee_amount
	doc.channel_partner = channel_partner
	doc.kyc_full_name = "Test Buyer"
	doc.kyc_nic_or_passport = "123456789V"
	doc.kyc_address = "1 Test Road"
	doc.insert(ignore_permissions=True)
	return doc


class _CommissionTestBase(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def _contract(self, *, channel_partner=None, agreed_price=1000000):
		booking = _make_booking(self.unit, self.customer.name, channel_partner=channel_partner)
		return _make_sale_contract(
			self.unit, self.customer.name, self.plan.name, agreed_price, unit_booking=booking.name
		)


class TestCreateCommissionEntry(_CommissionTestBase):
	def test_no_entry_when_the_booking_has_no_channel_partner(self):
		contract = self._contract(channel_partner=None)
		self.assertIsNone(commission.create_commission_entry(contract))
		self.assertFalse(frappe.db.exists("Commission Entry", {"sale_contract": contract.name}))

	def test_no_entry_when_the_contract_has_no_unit_booking_at_all(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 1000000)
		self.assertIsNone(commission.create_commission_entry(contract))

	def test_percentage_commission_is_computed_from_agreed_price(self):
		partner = _make_channel_partner(self.suffix, commission_type="Percentage", commission_rate=2.5)
		contract = self._contract(channel_partner=partner.name, agreed_price=1000000)

		name = commission.create_commission_entry(contract)
		entry = frappe.get_doc("Commission Entry", name)
		self.assertEqual(entry.status, "Pending")
		self.assertAlmostEqual(flt(entry.basis_amount), 1000000, places=2)
		self.assertAlmostEqual(flt(entry.commission_amount), 25000, places=2)

	def test_fixed_commission_amount_is_snapshotted_not_the_percentage(self):
		partner = _make_channel_partner(
			self.suffix, commission_type="Fixed Amount", commission_rate=0, commission_amount=75000
		)
		contract = self._contract(channel_partner=partner.name, agreed_price=5000000)

		name = commission.create_commission_entry(contract)
		entry = frappe.get_doc("Commission Entry", name)
		self.assertAlmostEqual(flt(entry.commission_amount), 75000, places=2)

	def test_a_later_change_to_the_partners_rate_does_not_alter_an_existing_entry(self):
		partner = _make_channel_partner(self.suffix, commission_type="Percentage", commission_rate=2.0)
		contract = self._contract(channel_partner=partner.name, agreed_price=1000000)
		name = commission.create_commission_entry(contract)

		frappe.db.set_value("Channel Partner", partner.name, "commission_rate", 10.0)

		entry = frappe.get_doc("Commission Entry", name)
		self.assertAlmostEqual(flt(entry.commission_amount), 20000, places=2)


class TestSaleContractIntegration(_CommissionTestBase):
	def test_submitting_a_contract_with_a_channel_partner_creates_a_commission_entry(self):
		partner = _make_channel_partner(self.suffix)
		contract = self._contract(channel_partner=partner.name, agreed_price=2000000)
		contract.submit()

		entry_name = frappe.db.get_value("Commission Entry", {"sale_contract": contract.name}, "name")
		self.assertTrue(entry_name)
		self.assertEqual(frappe.db.get_value("Commission Entry", entry_name, "status"), "Pending")

	def test_cancelling_the_contract_voids_a_pending_commission_entry(self):
		partner = _make_channel_partner(self.suffix)
		contract = self._contract(channel_partner=partner.name)
		contract.submit()
		contract.cancel()

		entry_name = frappe.db.get_value("Commission Entry", {"sale_contract": contract.name}, "name")
		self.assertEqual(frappe.db.get_value("Commission Entry", entry_name, "status"), "Void")

	def test_cancelling_the_contract_never_voids_an_already_paid_commission_entry(self):
		partner = _make_channel_partner(self.suffix)
		contract = self._contract(channel_partner=partner.name)
		contract.submit()

		entry_name = frappe.db.get_value("Commission Entry", {"sale_contract": contract.name}, "name")
		commission.approve(entry_name)
		commission.mark_paid(entry_name)

		contract.cancel()

		self.assertEqual(frappe.db.get_value("Commission Entry", entry_name, "status"), "Paid")


class TestLifecycle(_CommissionTestBase):
	def _pending_entry(self):
		partner = _make_channel_partner(self.suffix, commission_rate=3.0)
		contract = self._contract(channel_partner=partner.name, agreed_price=1000000)
		return commission.create_commission_entry(contract)

	def test_approve_requires_pending_status(self):
		name = self._pending_entry()
		commission.approve(name)
		with self.assertRaises(frappe.ValidationError):
			commission.approve(name)

	def test_mark_paid_requires_approved_status(self):
		name = self._pending_entry()
		with self.assertRaises(frappe.ValidationError):
			commission.mark_paid(name)

	def test_mark_paid_posts_a_journal_entry_and_marks_paid(self):
		name = self._pending_entry()
		commission.approve(name)
		je_name = commission.mark_paid(name)

		entry = frappe.get_doc("Commission Entry", name)
		self.assertEqual(entry.status, "Paid")
		self.assertEqual(entry.journal_entry, je_name)
		self.assertTrue(entry.paid_on)

		je = frappe.get_doc("Journal Entry", je_name)
		self.assertEqual(je.docstatus, 1)
		self.assertAlmostEqual(
			flt(sum(row.debit_in_account_currency for row in je.accounts)), flt(entry.commission_amount), places=2
		)
		self.assertAlmostEqual(
			flt(sum(row.credit_in_account_currency for row in je.accounts)), flt(entry.commission_amount), places=2
		)

	def test_status_cannot_be_edited_directly_outside_the_service_functions(self):
		name = self._pending_entry()
		entry = frappe.get_doc("Commission Entry", name)
		entry.status = "Approved"
		with self.assertRaises(frappe.ValidationError):
			entry.save(ignore_permissions=True)
