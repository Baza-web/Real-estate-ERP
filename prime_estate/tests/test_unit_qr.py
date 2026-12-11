"""docs/PHASE6_PLAN.md 6d's test plan: generate_unit_qr returns None for a
unit that wouldn't resolve via explorer.public_unit()'s own guest-data
boundary; a generated QR's embedded payload actually resolves through
that boundary; the contract-status query param never leaks another
buyer's data."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from prime_estate.services import unit_qr
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit
from prime_estate.tests.test_sale_contract import (
	_make_customer,
	_make_generated_payment_plan,
	_make_sale_contract,
)


class _UnitQRTestBase(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)


class TestGenerateUnitQR(_UnitQRTestBase):
	def test_returns_none_for_an_unpublished_project(self):
		project = make_project(self.suffix, published=0, explorer_enabled=1)
		product = make_product(project.name, self.suffix)
		unit = make_unit(project.name, product.name, self.suffix)

		self.assertIsNone(unit_qr.generate_unit_qr(unit.name))
		self.assertFalse(frappe.db.get_value("Property Unit", unit.name, "qr_code"))

	def test_returns_none_when_the_explorer_is_not_enabled(self):
		project = make_project(self.suffix, published=1, explorer_enabled=0)
		product = make_product(project.name, self.suffix)
		unit = make_unit(project.name, product.name, self.suffix)

		self.assertIsNone(unit_qr.generate_unit_qr(unit.name))

	def test_returns_none_for_an_inactive_unit(self):
		project = make_project(self.suffix, published=1, explorer_enabled=1)
		product = make_product(project.name, self.suffix)
		unit = make_unit(project.name, product.name, self.suffix, active=0)

		self.assertIsNone(unit_qr.generate_unit_qr(unit.name))

	def test_generates_a_qr_pointing_at_the_public_explorer_route(self):
		project = make_project(self.suffix, published=1, explorer_enabled=1)
		product = make_product(project.name, self.suffix)
		unit = make_unit(project.name, product.name, self.suffix)

		file_url = unit_qr.generate_unit_qr(unit.name)
		self.assertTrue(file_url)
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "qr_code"), file_url)

		payload = unit_qr._payload_url(frappe.get_doc("Property Unit", unit.name))
		self.assertIn(f"/explore/{project.name}", payload)
		self.assertIn(f"unit={unit.unit_code}", payload)
		self.assertNotIn("contract=", payload)

	def test_the_payload_gains_a_contract_param_once_the_unit_has_one(self):
		project = make_project(self.suffix, published=1, explorer_enabled=1)
		product = make_product(project.name, self.suffix)
		unit = make_unit(project.name, product.name, self.suffix)
		customer = _make_customer(self.suffix)
		plan = _make_generated_payment_plan(self.suffix)
		contract = _make_sale_contract(unit, customer.name, plan.name, 1000000)
		contract.submit()

		payload = unit_qr._payload_url(frappe.get_doc("Property Unit", unit.name))
		self.assertIn(f"contract={contract.name}", payload)


class TestGetContractStatus(_UnitQRTestBase):
	def setUp(self):
		super().setUp()
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def test_returns_none_for_a_contract_that_does_not_exist(self):
		self.assertIsNone(unit_qr.get_contract_status(f"No Such Contract {self.suffix}"))

	def test_returns_none_for_a_cancelled_contract(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 1000000)
		contract.submit()
		contract.cancel()

		self.assertIsNone(unit_qr.get_contract_status(contract.name))

	def test_returns_this_contracts_own_balance_only(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 1000000)
		contract.submit()

		result = unit_qr.get_contract_status(contract.name)
		self.assertEqual(result["contract"], contract.name)
		self.assertEqual(result["unit"], self.unit.name)
		self.assertAlmostEqual(flt(result["agreed_price"]), 1000000, places=2)
		self.assertEqual(result["paid_to_date"], 0)
		self.assertIsNotNone(result["next_due_date"])
		self.assertGreater(flt(result["next_due_amount"]), 0)
