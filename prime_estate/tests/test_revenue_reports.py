"""docs/PHASE5_PLAN.md 5e's test plan: each report's numbers match hand-
computed totals from the same submitted-Revenue-Run data."""

import frappe
from frappe.utils import flt, today

from prime_estate.revenue.report.contract_asset_vs_liability import contract_asset_vs_liability
from prime_estate.revenue.report.revenue_reconciliation import revenue_reconciliation
from prime_estate.revenue.report.revenue_waterfall import revenue_waterfall
from prime_estate.services import invoicing, revenue_run
from prime_estate.tests import make_building
from prime_estate.tests.test_revenue import _post_je
from prime_estate.tests.test_revenue_run import RevenueRunTestCase


class TestRevenueWaterfall(RevenueRunTestCase):
	def test_sums_revenue_and_cost_by_building_and_month(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		self._make_contract(4_000_000, "Over Time")

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		run.submit()

		_, data = revenue_waterfall.execute({"building": self.building.name})
		self.assertEqual(len(data), 1)
		row = data[0]
		self.assertEqual(row["building"], self.building.name)
		self.assertAlmostEqual(flt(row["revenue_recognised"]), 2_000_000, places=2)
		self.assertAlmostEqual(flt(row["cost_of_sales_recognised"]), 5_000_000, places=2)
		self.assertAlmostEqual(flt(row["gross_profit"]), -3_000_000, places=2)

	def test_excludes_other_buildings(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		self._make_contract(4_000_000, "Over Time")
		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		run.submit()

		other_building = make_building(self.project.name, f"{self.suffix}-other")
		_, data = revenue_waterfall.execute({"building": other_building.name})
		self.assertEqual(data, [])


class TestContractAssetLiability(RevenueRunTestCase):
	def test_balance_and_classification_is_a_contract_asset_once_recognised_exceeds_invoiced(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		contract, _ = self._make_contract(4_000_000, "Over Time")
		invoicing.generate_due_invoices()  # down payment: 800,000

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		run.submit()  # recognises 2,000,000

		_, data = contract_asset_vs_liability.execute({"building": self.building.name})
		row = next(r for r in data if r["name"] == contract.revenue_contract)
		self.assertAlmostEqual(flt(row["invoiced_to_date"]), 800_000, places=2)
		self.assertAlmostEqual(flt(row["cumulative_revenue_recognized"]), 2_000_000, places=2)
		self.assertAlmostEqual(flt(row["balance"]), -1_200_000, places=2)
		self.assertEqual(row["classification"], "Contract Asset")

	def test_balance_and_classification_is_a_contract_liability_before_anything_is_recognised(self):
		contract, _ = self._make_contract(4_000_000, "Over Time")
		invoicing.generate_due_invoices()  # down payment: 800,000, nothing recognised yet

		_, data = contract_asset_vs_liability.execute({"building": self.building.name})
		row = next(r for r in data if r["name"] == contract.revenue_contract)
		self.assertAlmostEqual(flt(row["balance"]), 800_000, places=2)
		self.assertEqual(row["classification"], "Contract Liability")


class TestRevenueReconciliation(RevenueRunTestCase):
	def test_deltas_match_invoiced_collected_and_recognised_by_hand(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		contract, _ = self._make_contract(4_000_000, "Over Time")
		invoicing.generate_due_invoices()  # invoiced: 800,000
		invoicing.record_payment(contract.name, 500_000)  # collected: 500,000

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		run.submit()  # recognised: 2,000,000

		_, data = revenue_reconciliation.execute({"building": self.building.name})
		row = next(r for r in data if r["name"] == contract.revenue_contract)

		self.assertAlmostEqual(flt(row["invoiced_to_date"]), 800_000, places=2)
		self.assertAlmostEqual(flt(row["collected_to_date"]), 500_000, places=2)
		self.assertAlmostEqual(flt(row["revenue_recognized_to_date"]), 2_000_000, places=2)
		self.assertAlmostEqual(flt(row["invoiced_less_collected"]), 300_000, places=2)
		self.assertAlmostEqual(flt(row["invoiced_less_recognized"]), -1_200_000, places=2)
		self.assertAlmostEqual(flt(row["collected_less_recognized"]), -1_500_000, places=2)
