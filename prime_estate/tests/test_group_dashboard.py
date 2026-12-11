"""docs/PHASE7_PLAN.md 7c's test plan: an aggregation across zero
projects/contracts returns zeros/empty, not a crash; a cancelled contract
or a voided commission is excluded; the by-month chart buckets correctly
across a year boundary.

Frappe's IntegrationTestCase only rolls the DB back once per *class*, not
per test method (prime_estate/tests/__init__.py's own docstring) -- real
demo data already exists on this site by the time tests run, so every
assertion here is a before/after delta against freshly-suffixed records,
never an assumed-zero baseline.
"""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.project_catalogue.page.group_dashboard import group_dashboard as group_dashboard_page
from prime_estate.services import commission, group_dashboard
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit
from prime_estate.tests.test_commission import _make_booking, _make_channel_partner
from prime_estate.tests.test_sale_contract import (
	_make_customer,
	_make_generated_payment_plan,
	_make_sale_contract,
)


class TestUnitsSoldSummary(IntegrationTestCase):
	def test_counts_a_newly_sold_and_a_newly_available_unit_as_a_delta(self):
		suffix = frappe.generate_hash(length=8)
		ensure_test_company()
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		before = group_dashboard.units_sold_summary()

		make_unit(project.name, product.name, f"{suffix}-avail")
		unit = make_unit(project.name, product.name, f"{suffix}-sold")
		customer = _make_customer(suffix)
		plan = _make_generated_payment_plan(suffix)
		contract = _make_sale_contract(unit, customer.name, plan.name, 1_000_000)
		contract.submit()

		after = group_dashboard.units_sold_summary()
		self.assertEqual(after["total"], before["total"] + 2)
		self.assertEqual(after["sold"], before["sold"] + 1)


class TestCommissionPayableOutstanding(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def _submitted_contract_with_commission(self):
		partner = _make_channel_partner(self.suffix, commission_type="Percentage", commission_rate=2.0)
		booking = _make_booking(self.unit, self.customer.name, channel_partner=partner.name)
		contract = _make_sale_contract(
			self.unit, self.customer.name, self.plan.name, 1_000_000, unit_booking=booking.name
		)
		contract.submit()
		entry_name = frappe.db.get_value("Commission Entry", {"sale_contract": contract.name}, "name")
		return contract, entry_name

	def test_pending_is_not_outstanding_but_approved_is_and_void_removes_it_again(self):
		contract, entry_name = self._submitted_contract_with_commission()
		entry = frappe.get_doc("Commission Entry", entry_name)
		self.assertEqual(entry.status, "Pending")

		before_approval = group_dashboard.commission_payable_outstanding()
		commission.approve(entry_name)
		after_approval = group_dashboard.commission_payable_outstanding()
		self.assertAlmostEqual(after_approval, before_approval + entry.commission_amount)

		commission.void_for_contract(contract.name)
		after_void = group_dashboard.commission_payable_outstanding()
		self.assertAlmostEqual(after_void, before_approval)


class TestRecentActivity(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def _names(self, doctype):
		return {row["name"] for row in group_dashboard.recent_activity(limit=100000) if row["doctype"] == doctype}

	def test_a_cancelled_sale_contract_is_excluded(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 1_000_000)
		contract.submit()
		self.assertIn(contract.name, self._names("Sale Contract"))

		contract.cancel()
		self.assertNotIn(contract.name, self._names("Sale Contract"))

	def test_a_voided_commission_entry_is_excluded(self):
		partner = _make_channel_partner(self.suffix, commission_type="Percentage", commission_rate=2.0)
		booking = _make_booking(self.unit, self.customer.name, channel_partner=partner.name)
		contract = _make_sale_contract(
			self.unit, self.customer.name, self.plan.name, 1_000_000, unit_booking=booking.name
		)
		contract.submit()
		entry_name = frappe.db.get_value("Commission Entry", {"sale_contract": contract.name}, "name")
		self.assertIn(entry_name, self._names("Commission Entry"))

		commission.void_for_contract(contract.name)
		self.assertNotIn(entry_name, self._names("Commission Entry"))


class TestZeroStateAggregates(IntegrationTestCase):
	"""A date far enough in the past that nothing in this site's demo/test
	data predates it -- a cheap, real way to exercise "no matching rows"
	without mocking the DB, for every aggregate that reads a date-bounded
	window."""

	ANCIENT = "1900-01-01"

	def test_revenue_recognised_ytd_is_zero_not_none_for_a_year_with_no_runs(self):
		self.assertEqual(group_dashboard.revenue_recognised_ytd(as_of=self.ANCIENT), 0.0)

	def test_construction_spend_vs_budget_is_zero_for_zero_buildings_with_data(self):
		result = group_dashboard.construction_spend_vs_budget(as_of=self.ANCIENT)
		self.assertEqual(result, {"spend": 0.0, "budget": 0.0})


class TestRevenueVsConstructionByMonth(IntegrationTestCase):
	def test_buckets_every_month_across_a_year_boundary_even_with_no_data(self):
		rows = group_dashboard.revenue_vs_construction_by_month(as_of=date(1900, 2, 28), months=6)

		self.assertEqual(
			[row["month"] for row in rows],
			["1899-09", "1899-10", "1899-11", "1899-12", "1900-01", "1900-02"],
		)
		for row in rows:
			self.assertEqual(row["revenue"], 0.0)
			self.assertEqual(row["construction_spend"], 0.0)


class TestGetSummaryCurrencyConversion(IntegrationTestCase):
	def test_every_money_value_is_converted_through_the_given_currency(self):
		with patch(
			"prime_estate.project_catalogue.page.group_dashboard.group_dashboard.fx.convert",
			side_effect=lambda amount, currency: amount / 300,
		):
			summary = group_dashboard_page.get_summary(currency="USD")
		self.assertEqual(summary["currency"], "USD")
		self.assertAlmostEqual(
			summary["revenue_recognised_ytd"], group_dashboard.revenue_recognised_ytd() / 300
		)

	def test_flags_when_no_rate_is_available_for_the_chosen_currency(self):
		with patch(
			"prime_estate.project_catalogue.page.group_dashboard.group_dashboard.fx.convert",
			return_value=None,
		):
			summary = group_dashboard_page.get_summary(currency="EUR")
		self.assertTrue(summary["rate_unavailable"])
