"""docs/PHASE5_PLAN.md 5d's test plan: Over Time revenue/cost-of-sales exactly
matching hand-computed `% x amount - opening`, Point in Time recognising
nothing before handover and the full balance in the handover-period run, no
double-posting of an already fully recognised contract, the Contract Asset/
Liability JE split matching invoiced_to_date by hand, and cancelling a
submitted run reversing both JEs and the contracts' cumulative balances."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, today

from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import invoicing, revenue_run, unit_status
from prime_estate.tests import ensure_test_company, make_building, make_product, make_project, make_unit
from prime_estate.tests.test_revenue import _make_account, _post_je


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Revenue Run Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_generated_payment_plan(suffix: str, *, down_payment_percent=20, tenure_months=1):
	plan = frappe.new_doc("Payment Plan Template")
	plan.template_name = f"Test Revenue Run Plan {suffix}"
	plan.plan_type = "Down-payment + Monthly"
	plan.down_payment_percent = down_payment_percent
	plan.tenure_months = tenure_months
	plan.insert(ignore_permissions=True)
	payment_plan_template.generate_schedule(plan.name)
	plan.reload()
	return plan


class RevenueRunTestCase(IntegrationTestCase):
	"""Shared fixture: one Building with a Project Cost Estimate and an
	is_construction_cost-flagged Account to post cost against -- each test
	adds its own Revenue Contract(s) on top."""

	def setUp(self):
		self.company = ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)
		self.cost_account = _make_account(self.company, self.suffix, is_construction_cost=1)

	def _estimate(self, total_estimated_cost):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), -30),
				"total_estimated_cost": total_estimated_cost,
			}
		).insert(ignore_permissions=True)

	def _make_contract(self, agreed_price, method):
		suffix = frappe.generate_hash(length=8)
		product = make_product(self.project.name, suffix)
		unit = make_unit(self.project.name, product.name, suffix, building=self.building.name)
		customer = _make_customer(suffix)

		contract = frappe.new_doc("Sale Contract")
		contract.unit = unit.name
		contract.customer = customer.name
		contract.agreed_price = agreed_price
		contract.payment_plan_template = self.plan.name
		contract.insert(ignore_permissions=True)
		contract.submit()

		frappe.db.set_value("Revenue Contract", contract.revenue_contract, "revenue_recognition_method", method)
		return contract, unit


class TestComputeOverTime(RevenueRunTestCase):
	def test_revenue_and_cost_match_percent_times_amount_minus_opening(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)  # 50% complete
		contract_a, _ = self._make_contract(4_000_000, "Over Time")
		contract_b, _ = self._make_contract(6_000_000, "Over Time")

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))

		self.assertAlmostEqual(flt(run.percent_complete), 50.0, places=2)
		lines = {line.revenue_contract: line for line in run.lines}
		line_a, line_b = lines[contract_a.revenue_contract], lines[contract_b.revenue_contract]

		# estimated_unit_cost is the 10M estimate allocated by transaction_price share (4M:6M).
		self.assertAlmostEqual(flt(line_a.estimated_unit_cost), 4_000_000, places=2)
		self.assertAlmostEqual(flt(line_b.estimated_unit_cost), 6_000_000, places=2)
		self.assertAlmostEqual(flt(line_a.revenue_this_period), 2_000_000, places=2)
		self.assertAlmostEqual(flt(line_b.revenue_this_period), 3_000_000, places=2)
		self.assertAlmostEqual(flt(line_a.cost_of_sales_this_period), 2_000_000, places=2)
		self.assertAlmostEqual(flt(line_b.cost_of_sales_this_period), 3_000_000, places=2)

	def test_second_run_posts_only_the_delta(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)  # 50%
		self._make_contract(4_000_000, "Over Time")

		first = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		first.submit()

		_post_je(self.company, self.cost_account, self.building.name, 2_500_000, posting_date=add_days(today(), 1))  # 75%
		second = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, add_days(today(), 1)))

		line = second.lines[0]
		self.assertAlmostEqual(flt(line.opening_cumulative_revenue), 2_000_000, places=2)
		self.assertAlmostEqual(flt(line.revenue_this_period), 1_000_000, places=2)
		self.assertAlmostEqual(flt(line.closing_cumulative_revenue), 3_000_000, places=2)


class TestComputePointInTime(RevenueRunTestCase):
	def test_recognises_nothing_before_handover(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		self._make_contract(4_000_000, "Point in Time")

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		line = run.lines[0]

		self.assertEqual(flt(line.revenue_this_period), 0.0)
		self.assertEqual(flt(line.closing_cumulative_revenue), 0.0)

	def test_recognises_the_full_balance_in_the_handover_period_run(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		contract, unit = self._make_contract(4_000_000, "Point in Time")

		unit_status.transition(unit.name, "Registered", "Sale Contract", contract.name)
		unit_status.transition(unit.name, "Handed Over", "Sale Contract", contract.name)

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		line = run.lines[0]

		self.assertAlmostEqual(flt(line.revenue_this_period), 4_000_000, places=2)
		self.assertAlmostEqual(flt(line.closing_cumulative_revenue), 4_000_000, places=2)

	def test_a_run_after_the_handover_period_is_a_no_op(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		contract, unit = self._make_contract(4_000_000, "Point in Time")
		unit_status.transition(unit.name, "Registered", "Sale Contract", contract.name)
		unit_status.transition(unit.name, "Handed Over", "Sale Contract", contract.name)

		first = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		first.submit()

		second = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, add_days(today(), 1)))
		line = second.lines[0]

		self.assertEqual(flt(line.revenue_this_period), 0.0)
		self.assertAlmostEqual(flt(line.closing_cumulative_revenue), 4_000_000, places=2)


class TestPost(RevenueRunTestCase):
	def test_submit_posts_journal_entries_and_updates_the_contract(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		contract, _ = self._make_contract(4_000_000, "Over Time")

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		run.submit()
		run.reload()

		self.assertTrue(run.revenue_journal_entry)
		self.assertTrue(run.cost_of_sales_journal_entry)

		revenue_je = frappe.get_doc("Journal Entry", run.revenue_journal_entry)
		self.assertEqual(revenue_je.docstatus, 1)
		self.assertAlmostEqual(sum(flt(row.debit) for row in revenue_je.accounts), 2_000_000, places=2)
		self.assertTrue(all(row.property_unit for row in revenue_je.accounts))

		cost_je = frappe.get_doc("Journal Entry", run.cost_of_sales_journal_entry)
		# This is the only contract on the building, so it's allocated the
		# building's full 10,000,000 estimate, not just its own 4,000,000
		# price -- 50% of that is 5,000,000.
		self.assertAlmostEqual(sum(flt(row.debit) for row in cost_je.accounts), 5_000_000, places=2)

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertAlmostEqual(flt(revenue_contract.cumulative_revenue_recognized), 2_000_000, places=2)
		self.assertAlmostEqual(flt(revenue_contract.cumulative_cost_of_sales_recognized), 5_000_000, places=2)
		self.assertEqual(revenue_contract.status, "In Progress")

	def test_contract_asset_liability_split_matches_invoiced_amount(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)  # 50% complete
		self._make_contract(4_000_000, "Over Time")
		# Down payment (20% of 4,000,000 = 800,000) is due today -- invoice it for real.
		invoicing.generate_due_invoices()

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		line = run.lines[0]
		self.assertAlmostEqual(flt(line.invoiced_to_date), 800_000, places=2)
		self.assertAlmostEqual(flt(line.revenue_this_period), 2_000_000, places=2)
		# invoiced_to_date (800,000) - closing_cumulative_revenue (2,000,000): negative = Contract Asset.
		self.assertAlmostEqual(flt(line.contract_asset_liability_balance), -1_200_000, places=2)

		run.submit()
		revenue_je = frappe.get_doc("Journal Entry", run.revenue_journal_entry)
		liability_account = frappe.db.get_value("Company", self.company, "contract_liability_account")
		asset_account = frappe.db.get_value("Company", self.company, "contract_asset_account")
		liability_row = next(row for row in revenue_je.accounts if row.account == liability_account)
		asset_row = next(row for row in revenue_je.accounts if row.account == asset_account)

		self.assertAlmostEqual(flt(liability_row.debit), 800_000, places=2)
		self.assertAlmostEqual(flt(asset_row.debit), 1_200_000, places=2)

	def test_a_fully_recognised_contract_is_untouched_by_a_later_run(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 10_000_000)  # 100% complete
		contract, _ = self._make_contract(4_000_000, "Over Time")

		first = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		first.submit()
		self.assertEqual(
			frappe.db.get_value("Revenue Contract", contract.revenue_contract, "status"), "Fully Recognised"
		)

		second = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, add_days(today(), 1)))
		line = next(line for line in second.lines if line.revenue_contract == contract.revenue_contract)
		self.assertEqual(flt(line.revenue_this_period), 0.0)

		second.submit()
		second.reload()
		self.assertFalse(second.revenue_journal_entry)
		self.assertFalse(second.cost_of_sales_journal_entry)


class TestCancel(RevenueRunTestCase):
	def test_cancel_reverses_the_journal_entries_and_rolls_back_balances(self):
		self._estimate(10_000_000)
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		contract, _ = self._make_contract(4_000_000, "Over Time")

		run = frappe.get_doc("Revenue Run", revenue_run.generate(self.building.name, today()))
		run.submit()
		revenue_je, cost_je = run.revenue_journal_entry, run.cost_of_sales_journal_entry

		run.cancel()

		self.assertEqual(frappe.db.get_value("Journal Entry", revenue_je, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Journal Entry", cost_je, "docstatus"), 2)

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(flt(revenue_contract.cumulative_revenue_recognized), 0.0)
		self.assertEqual(flt(revenue_contract.cumulative_cost_of_sales_recognized), 0.0)
		self.assertEqual(revenue_contract.status, "Pending Computation")
