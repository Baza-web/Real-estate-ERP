import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, today

from prime_estate.services import construction, revenue
from prime_estate.tests import ensure_test_company, make_building, make_project
from prime_estate.tests.test_revenue import _make_account


def _make_cost_code(building: str, code: str, suffix: str) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Cost Code",
			"building": building,
			"code": f"{code}-{suffix}",
			"description": f"Test {code} {suffix}",
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _make_boq(building: str, effective_from, items: list) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Bill of Quantities",
			"building": building,
			"effective_from": effective_from,
			"items": items,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _make_supplier(suffix: str) -> str:
	name = f"Test Contractor {suffix}"
	if frappe.db.exists("Supplier", name):
		return name
	frappe.get_doc({"doctype": "Supplier", "supplier_name": name, "supplier_type": "Company"}).insert(
		ignore_permissions=True
	)
	return name


class TestBudgetLookups(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)
		self.cost_code = _make_cost_code(self.building.name, "CC", self.suffix)

	def test_no_boq_returns_zero(self):
		self.assertEqual(construction.boq_amount_for_cost_code(self.building.name, self.cost_code), 0.0)
		self.assertEqual(construction.current_budget(self.building.name, self.cost_code), 0.0)

	def test_picks_the_latest_boq_on_or_before_as_of(self):
		_make_boq(
			self.building.name,
			add_days(today(), -60),
			[{"cost_code": self.cost_code, "description": "Old scope", "quantity": 10, "rate": 1000}],
		)
		_make_boq(
			self.building.name,
			add_days(today(), -10),
			[{"cost_code": self.cost_code, "description": "Revised scope", "quantity": 20, "rate": 1000}],
		)
		_make_boq(
			self.building.name,
			add_days(today(), 10),
			[{"cost_code": self.cost_code, "description": "Future scope", "quantity": 999, "rate": 1000}],
		)

		self.assertEqual(construction.boq_amount_for_cost_code(self.building.name, self.cost_code), 20_000)

	def test_current_budget_adds_variation_orders_on_or_before_as_of(self):
		_make_boq(
			self.building.name,
			add_days(today(), -60),
			[{"cost_code": self.cost_code, "description": "Base scope", "quantity": 10, "rate": 1000}],
		)
		frappe.get_doc(
			{
				"doctype": "Variation Order",
				"building": self.building.name,
				"cost_code": self.cost_code,
				"effective_from": add_days(today(), -30),
				"revised_quantity": 5,
				"revised_rate": 1000,
				"reason": "Extra scope",
			}
		).insert(ignore_permissions=True)
		# A future variation order must not count yet.
		frappe.get_doc(
			{
				"doctype": "Variation Order",
				"building": self.building.name,
				"cost_code": self.cost_code,
				"effective_from": add_days(today(), 30),
				"revised_quantity": 100,
				"revised_rate": 1000,
				"reason": "Not yet effective",
			}
		).insert(ignore_permissions=True)

		self.assertEqual(construction.current_budget(self.building.name, self.cost_code), 10_000 + 5_000)


class TestProgressClaim(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)
		self.cost_code = _make_cost_code(self.building.name, "CC", self.suffix)
		self.company = frappe.db.get_value("Development Project", self.project.name, "company")
		self.expense_account = _make_account(self.company, self.suffix, is_construction_cost=1)
		self.contractor = _make_supplier(self.suffix)

	def _submit_claim(self, **kwargs):
		fields = dict(
			doctype="Progress Claim",
			building=self.building.name,
			cost_code=self.cost_code,
			contractor=self.contractor,
			period_end_date=today(),
			construction_expense_account=self.expense_account,
			certified_value=1_000_000,
			retention_percent=10,
		)
		fields.update(kwargs)
		doc = frappe.get_doc(fields)
		doc.insert(ignore_permissions=True)
		doc.submit()
		return doc

	def test_rejects_a_cost_code_from_another_building(self):
		other_building = make_building(self.project.name, self.suffix + "-other")
		other_cost_code = _make_cost_code(other_building.name, "OTHER", self.suffix)
		with self.assertRaises(frappe.ValidationError):
			self._submit_claim(cost_code=other_cost_code)

	def test_rejects_an_expense_account_not_flagged_construction_cost(self):
		non_construction_account = _make_account(self.company, self.suffix + "-noncc", is_construction_cost=0)
		with self.assertRaises(frappe.ValidationError):
			self._submit_claim(construction_expense_account=non_construction_account)

	def test_retention_and_net_payable_are_computed(self):
		claim = self._submit_claim(certified_value=1_000_000, retention_percent=10, advance_recovery=50_000)
		self.assertEqual(claim.retention_held, 100_000)
		self.assertEqual(claim.net_payable, 1_000_000 - 100_000 - 50_000)

	def test_submit_raises_a_purchase_invoice_feeding_cost_incurred_to_date(self):
		claim = self._submit_claim(certified_value=2_000_000, retention_percent=10)

		self.assertTrue(claim.purchase_invoice)
		self.assertTrue(claim.retention_journal_entry)
		self.assertEqual(revenue.cost_incurred_to_date(self.building.name), 2_000_000)
		self.assertEqual(construction.actual_for_cost_code(self.building.name, self.cost_code), 2_000_000)

		invoice = frappe.get_doc("Purchase Invoice", claim.purchase_invoice)
		self.assertEqual(invoice.docstatus, 1)
		self.assertEqual(flt(invoice.grand_total), 2_000_000)

	def test_a_claim_with_no_retention_or_advance_posts_no_journal_entry(self):
		claim = self._submit_claim(certified_value=500_000, retention_percent=0, advance_recovery=0)
		self.assertFalse(claim.retention_journal_entry)

	def test_cancel_reverses_both_postings_and_cost_drops_to_zero(self):
		claim = self._submit_claim(certified_value=1_500_000, retention_percent=10)
		self.assertEqual(revenue.cost_incurred_to_date(self.building.name), 1_500_000)

		claim.cancel()

		self.assertEqual(revenue.cost_incurred_to_date(self.building.name), 0.0)
		self.assertEqual(frappe.db.get_value("Purchase Invoice", claim.purchase_invoice, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Journal Entry", claim.retention_journal_entry, "docstatus"), 2)


class TestRetentionRelease(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.building = make_building(self.project.name, self.suffix)
		self.cost_code = _make_cost_code(self.building.name, "CC", self.suffix)
		self.company = frappe.db.get_value("Development Project", self.project.name, "company")
		self.expense_account = _make_account(self.company, self.suffix, is_construction_cost=1)
		self.contractor = _make_supplier(self.suffix)

		self.claim = frappe.get_doc(
			{
				"doctype": "Progress Claim",
				"building": self.building.name,
				"cost_code": self.cost_code,
				"contractor": self.contractor,
				"period_end_date": today(),
				"construction_expense_account": self.expense_account,
				"certified_value": 1_000_000,
				"retention_percent": 10,
			}
		)
		self.claim.insert(ignore_permissions=True)
		self.claim.submit()

	def test_rejects_a_release_exceeding_retention_held(self):
		release = frappe.get_doc(
			{
				"doctype": "Retention Release",
				"progress_claim": self.claim.name,
				"release_date": today(),
				"release_amount": 200_000,
			}
		)
		with self.assertRaises(frappe.ValidationError):
			release.insert(ignore_permissions=True)

	def test_two_releases_cannot_together_exceed_retention_held(self):
		first = frappe.get_doc(
			{
				"doctype": "Retention Release",
				"progress_claim": self.claim.name,
				"release_date": today(),
				"release_amount": 60_000,
			}
		)
		first.insert(ignore_permissions=True)
		first.submit()

		second = frappe.get_doc(
			{
				"doctype": "Retention Release",
				"progress_claim": self.claim.name,
				"release_date": today(),
				"release_amount": 50_000,
			}
		)
		with self.assertRaises(frappe.ValidationError):
			second.insert(ignore_permissions=True)

	def test_a_valid_release_posts_a_journal_entry(self):
		release = frappe.get_doc(
			{
				"doctype": "Retention Release",
				"progress_claim": self.claim.name,
				"release_date": today(),
				"release_amount": 100_000,
			}
		)
		release.insert(ignore_permissions=True)
		release.submit()

		self.assertTrue(release.journal_entry)
		self.assertEqual(construction.released_retention_to_date(self.claim.name), 100_000)
