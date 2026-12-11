import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from prime_estate.services import revenue
from prime_estate.tests import ensure_test_company, make_building, make_project


def _make_account(company: str, suffix: str, is_construction_cost: int) -> str:
	parent = frappe.db.get_value("Account", {"company": company, "account_name": "Direct Expenses", "is_group": 1})
	doc = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": f"Test Account {suffix}",
			"company": company,
			"parent_account": parent,
			"is_group": 0,
			"is_construction_cost": is_construction_cost,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _post_je(company: str, debit_account: str, building: str, amount: float, posting_date=None) -> str:
	je = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": posting_date or today(),
			"accounts": [
				{"account": debit_account, "debit_in_account_currency": amount, "building": building},
				{"account": "Cash - PEDPL", "credit_in_account_currency": amount},
			],
		}
	)
	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


class TestGetCostEstimate(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)

	def test_no_estimate_returns_none(self):
		self.assertIsNone(revenue.get_cost_estimate(self.building.name))

	def test_returns_the_only_estimate(self):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), -30),
				"total_estimated_cost": 100_000_000,
			}
		).insert(ignore_permissions=True)

		estimate = revenue.get_cost_estimate(self.building.name)
		self.assertEqual(estimate.total_estimated_cost, 100_000_000)

	def test_picks_the_latest_revision_on_or_before_as_of(self):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), -60),
				"total_estimated_cost": 100_000_000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), -10),
				"total_estimated_cost": 120_000_000,
			}
		).insert(ignore_permissions=True)

		self.assertEqual(
			revenue.get_cost_estimate(self.building.name, as_of=add_days(today(), -20)).total_estimated_cost,
			100_000_000,
		)
		self.assertEqual(revenue.get_cost_estimate(self.building.name).total_estimated_cost, 120_000_000)

	def test_a_future_revision_is_never_picked(self):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), 30),
				"total_estimated_cost": 999_000_000,
			}
		).insert(ignore_permissions=True)

		self.assertIsNone(revenue.get_cost_estimate(self.building.name))


class TestCostIncurredToDate(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)
		self.other_building = make_building(self.project.name, f"{self.suffix}-other")
		self.cost_account = _make_account(self.company, self.suffix, is_construction_cost=1)
		self.non_cost_account = _make_account(self.company, f"{self.suffix}-nc", is_construction_cost=0)

	def test_no_flagged_accounts_posted_returns_zero(self):
		self.assertEqual(revenue.cost_incurred_to_date(self.building.name), 0.0)

	def test_sums_only_flagged_accounts_for_this_building(self):
		_post_je(self.company, self.cost_account, self.building.name, 5_000_000)
		_post_je(self.company, self.non_cost_account, self.building.name, 1_000_000)
		_post_je(self.company, self.cost_account, self.other_building.name, 2_000_000)

		self.assertEqual(revenue.cost_incurred_to_date(self.building.name), 5_000_000)

	def test_excludes_entries_posted_after_as_of(self):
		_post_je(self.company, self.cost_account, self.building.name, 3_000_000, posting_date=add_days(today(), -5))
		_post_je(self.company, self.cost_account, self.building.name, 4_000_000, posting_date=add_days(today(), 5))

		self.assertEqual(
			revenue.cost_incurred_to_date(self.building.name, as_of=today()),
			3_000_000,
		)


class TestPercentComplete(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)
		self.cost_account = _make_account(self.company, self.suffix, is_construction_cost=1)

	def test_no_estimate_yet_returns_none_not_a_guessed_number(self):
		_post_je(self.company, self.cost_account, self.building.name, 1_000_000)
		self.assertIsNone(revenue.percent_complete(self.building.name))

	def test_computes_the_cost_over_estimate_ratio(self):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), -30),
				"total_estimated_cost": 10_000_000,
			}
		).insert(ignore_permissions=True)
		_post_je(self.company, self.cost_account, self.building.name, 2_500_000)

		self.assertEqual(revenue.percent_complete(self.building.name), 0.25)

	def test_is_clamped_to_one_even_if_cost_overruns_the_estimate(self):
		frappe.get_doc(
			{
				"doctype": "Project Cost Estimate",
				"building": self.building.name,
				"effective_from": add_days(today(), -30),
				"total_estimated_cost": 1_000_000,
			}
		).insert(ignore_permissions=True)
		_post_je(self.company, self.cost_account, self.building.name, 1_500_000)

		self.assertEqual(revenue.percent_complete(self.building.name), 1.0)
