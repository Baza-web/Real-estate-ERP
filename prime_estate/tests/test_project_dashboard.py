"""docs/PHASE4_PLAN.md 4c's test plan: dashboard summary counts/values match
hand-computed totals from demo data, in LKR and in a converted currency."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.project_catalogue.page.project_dashboard import project_dashboard
from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.services import sales_access
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_customer(suffix: str):
	doc = frappe.new_doc("Customer")
	doc.customer_name = f"Test Dashboard Buyer {suffix}"
	doc.customer_type = "Individual"
	doc.customer_group = "Individual"
	doc.territory = "Sri Lanka"
	doc.insert(ignore_permissions=True)
	return doc


def _make_payment_plan(suffix: str):
	doc = frappe.new_doc("Payment Plan Template")
	doc.template_name = f"Test Dashboard Plan {suffix}"
	doc.plan_type = "Down-payment + Monthly"
	doc.down_payment_percent = 20
	doc.tenure_months = 4
	doc.insert(ignore_permissions=True)
	payment_plan_template.generate_schedule(doc.name)
	doc.reload()
	return doc


def _sell_unit(unit, customer, plan_name, agreed_price):
	contract = frappe.new_doc("Sale Contract")
	contract.unit = unit.name
	contract.customer = customer
	contract.agreed_price = agreed_price
	contract.payment_plan_template = plan_name
	contract.insert(ignore_permissions=True)
	contract.submit()
	return contract


class TestProjectDashboard(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)

		self.available_a = make_unit(self.project.name, self.product.name, f"{self.suffix}-a", list_price=10_000_000)
		self.available_b = make_unit(self.project.name, self.product.name, f"{self.suffix}-b", list_price=12_000_000)
		self.held = make_unit(
			self.project.name, self.product.name, f"{self.suffix}-c", status="Held", list_price=9_000_000
		)

		customer = _make_customer(self.suffix)
		plan = _make_payment_plan(self.suffix)
		self.sold_unit = make_unit(self.project.name, self.product.name, f"{self.suffix}-d", list_price=11_000_000)
		self.contract = _sell_unit(self.sold_unit, customer.name, plan.name, agreed_price=10_500_000)

	def test_available_bucket_sums_list_price_in_lkr(self):
		summary = project_dashboard.get_summary(self.project.name, "LKR")
		self.assertEqual(summary["available"]["count"], 2)
		self.assertEqual(summary["available"]["value"], 22_000_000)

	def test_in_progress_bucket_counts_held_units(self):
		summary = project_dashboard.get_summary(self.project.name, "LKR")
		self.assertEqual(summary["in_progress"]["count"], 1)
		self.assertEqual(summary["in_progress"]["value"], 9_000_000)

	def test_sold_bucket_uses_the_contracts_agreed_price_not_list_price(self):
		summary = project_dashboard.get_summary(self.project.name, "LKR")
		self.assertEqual(summary["sold"]["count"], 1)
		self.assertEqual(summary["sold"]["value"], 10_500_000)

	def test_per_status_breakdown_matches_the_group_totals(self):
		summary = project_dashboard.get_summary(self.project.name, "LKR")
		by_status = {row["status"]: row for row in summary["statuses"]}
		self.assertEqual(by_status["Available"]["count"], 2)
		self.assertEqual(by_status["Held"]["count"], 1)
		self.assertEqual(by_status["Agreement Signed"]["count"], 1)
		self.assertEqual(by_status["Agreement Signed"]["value"], 10_500_000)

	def test_converts_every_value_through_the_given_currency(self):
		with patch(
			"prime_estate.project_catalogue.page.project_dashboard.project_dashboard.fx.convert",
			side_effect=lambda amount, currency: amount / 300,
		):
			summary = project_dashboard.get_summary(self.project.name, "USD")
		self.assertAlmostEqual(summary["available"]["value"], 22_000_000 / 300)
		self.assertAlmostEqual(summary["sold"]["value"], 10_500_000 / 300)
		self.assertEqual(summary["currency"], "USD")

	def test_flags_when_no_rate_is_available_for_the_chosen_currency(self):
		with patch(
			"prime_estate.project_catalogue.page.project_dashboard.project_dashboard.fx.convert",
			return_value=None,
		):
			summary = project_dashboard.get_summary(self.project.name, "EUR")
		self.assertTrue(summary["rate_unavailable"])
		self.assertIsNone(summary["available"]["value"])

	def test_throws_for_a_project_the_user_cannot_read(self):
		"""A Sales Executive scoped to a *different* project (User Permission
		restriction only kicks in once a user has at least one grant for the
		doctype -- with none at all, the bare role permission would let them
		read everything, which is not the scenario this is guarding)."""
		as_user = frappe.session.user
		other_project = make_project(f"{self.suffix}-other")
		other_user = f"no-access-{self.suffix}@example.com"
		if not frappe.db.exists("User", other_user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": other_user,
					"first_name": "No Access",
					"user_type": "System User",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales Executive"}],
				}
			).insert(ignore_permissions=True)
		sales_access.grant(other_user, [other_project.name])
		try:
			frappe.set_user(other_user)
			with self.assertRaises(frappe.PermissionError):
				project_dashboard.get_summary(self.project.name, "LKR")
		finally:
			frappe.set_user(as_user)
