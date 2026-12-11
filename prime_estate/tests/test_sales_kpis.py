"""docs/PHASE6_PLAN.md 6c's test plan: actual_for_period sums only
submitted, non-cancelled contracts within the period; pct_of_target is
None (never a guessed 0) when no Sales Target exists yet for that exact
executive/period/project combination."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, getdate

from prime_estate.services import sales_kpis
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit
from prime_estate.tests.test_sale_contract import (
	_make_customer,
	_make_generated_payment_plan,
	_make_sale_contract,
)


def _make_user(suffix: str) -> str:
	email = f"test-kpi-exec-{suffix}@example.com"
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": f"Test KPI Exec {suffix}",
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
	return email


class TestActualForPeriod(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)
		self.executive = _make_user(self.suffix)
		self.period = "2026-06"

	def _unit(self):
		return make_unit(self.project.name, self.product.name, frappe.generate_hash(length=6))

	def _contract(self, agreed_price, contract_date, owner=None):
		contract = _make_sale_contract(
			self._unit(), self.customer.name, self.plan.name, agreed_price, contract_date=contract_date
		)
		contract.submit()
		frappe.db.set_value("Sale Contract", contract.name, "owner", owner or self.executive)
		contract.reload()
		return contract

	def test_sums_only_submitted_non_cancelled_contracts_within_the_period(self):
		self._contract(1000000, getdate("2026-06-15"))
		self._contract(2000000, getdate("2026-07-01"))  # outside the period
		cancelled = self._contract(5000000, getdate("2026-06-10"))
		cancelled.cancel()

		result = sales_kpis.actual_for_period(self.executive, self.period)
		self.assertAlmostEqual(flt(result["actual_amount"]), 1000000, places=2)
		self.assertEqual(result["actual_units"], 1)

	def test_ignores_contracts_owned_by_a_different_executive(self):
		other_executive = _make_user(frappe.generate_hash(length=6))
		self._contract(1000000, getdate("2026-06-15"))
		self._contract(3000000, getdate("2026-06-15"), owner=other_executive)

		result = sales_kpis.actual_for_period(self.executive, self.period)
		self.assertAlmostEqual(flt(result["actual_amount"]), 1000000, places=2)
		self.assertEqual(result["actual_units"], 1)

	def test_filters_to_the_given_project_only(self):
		other_project = make_project(frappe.generate_hash(length=8))
		other_product = make_product(other_project.name, frappe.generate_hash(length=8))
		other_unit = make_unit(other_project.name, other_product.name, frappe.generate_hash(length=6))
		other_contract = _make_sale_contract(
			other_unit, self.customer.name, self.plan.name, 3000000, contract_date=getdate("2026-06-15")
		)
		other_contract.submit()
		frappe.db.set_value("Sale Contract", other_contract.name, "owner", self.executive)

		self._contract(1000000, getdate("2026-06-15"))

		result = sales_kpis.actual_for_period(self.executive, self.period, self.project.name)
		self.assertAlmostEqual(flt(result["actual_amount"]), 1000000, places=2)
		self.assertEqual(result["actual_units"], 1)

	def test_pct_of_target_is_none_when_no_target_exists_yet(self):
		self._contract(1000000, getdate("2026-06-15"))

		result = sales_kpis.actual_for_period(self.executive, self.period)
		self.assertIsNone(result["target_amount"])
		self.assertIsNone(result["target_units"])
		self.assertIsNone(result["pct_of_target"])

	def test_pct_of_target_is_computed_against_the_matching_target(self):
		frappe.get_doc(
			{
				"doctype": "Sales Target",
				"sales_executive": self.executive,
				"period": self.period,
				"target_amount": 2000000,
				"target_units": 2,
			}
		).insert(ignore_permissions=True)
		self._contract(1000000, getdate("2026-06-15"))

		result = sales_kpis.actual_for_period(self.executive, self.period)
		self.assertAlmostEqual(flt(result["target_amount"]), 2000000, places=2)
		self.assertAlmostEqual(flt(result["pct_of_target"]), 50.0, places=2)

	def test_a_project_scoped_target_does_not_match_an_unscoped_lookup(self):
		frappe.get_doc(
			{
				"doctype": "Sales Target",
				"sales_executive": self.executive,
				"period": self.period,
				"development_project": self.project.name,
				"target_amount": 500000,
			}
		).insert(ignore_permissions=True)

		result = sales_kpis.actual_for_period(self.executive, self.period)
		self.assertIsNone(result["target_amount"])


class TestSalesTargetValidation(IntegrationTestCase):
	def setUp(self):
		self.executive = _make_user(frappe.generate_hash(length=8))

	def test_rejects_a_malformed_period(self):
		doc = frappe.new_doc("Sales Target")
		doc.sales_executive = self.executive
		doc.period = "2026-13"
		doc.target_amount = 1000000
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)

	def test_the_same_executive_period_project_cannot_be_entered_twice(self):
		frappe.get_doc(
			{
				"doctype": "Sales Target",
				"sales_executive": self.executive,
				"period": "2026-08",
				"target_amount": 1000000,
			}
		).insert(ignore_permissions=True)

		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(
				{
					"doctype": "Sales Target",
					"sales_executive": self.executive,
					"period": "2026-08",
					"target_amount": 2000000,
				}
			).insert(ignore_permissions=True)
