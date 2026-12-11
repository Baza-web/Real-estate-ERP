"""docs/PHASE2_PLAN.md 2c's test plan: Sale Contract's generated monthly
payment schedule, and the submit/cancel flow it drives (unit status +
Revenue Contract stub)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from prime_estate.sales_pipeline.doctype.payment_plan_template import payment_plan_template
from prime_estate.tests import ensure_test_company, make_building, make_product, make_project, make_unit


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
	doc.template_name = f"Test Sale Contract Plan {suffix}"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


def _make_generated_payment_plan(suffix: str, *, down_payment_percent=20, tenure_months=4):
	plan = _make_payment_plan(
		suffix,
		plan_type="Down-payment + Monthly",
		down_payment_percent=down_payment_percent,
		tenure_months=tenure_months,
	)
	payment_plan_template.generate_schedule(plan.name)
	plan.reload()
	return plan


def _make_sale_contract(unit, customer: str, payment_plan_template_name: str, agreed_price: float, **kwargs):
	doc = frappe.new_doc("Sale Contract")
	doc.unit = unit.name
	doc.customer = customer
	doc.agreed_price = agreed_price
	doc.payment_plan_template = payment_plan_template_name
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


class TestGenerateSchedule(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)

	def test_schedule_rows_sum_to_the_full_agreed_price(self):
		plan = _make_generated_payment_plan(self.suffix, down_payment_percent=25, tenure_months=5)
		contract = _make_sale_contract(self.unit, self.customer.name, plan.name, 4000000)

		self.assertEqual(len(contract.schedule), 6)  # 1 down payment + 5 instalments
		total = sum(flt(row.payment_amount) for row in contract.schedule)
		self.assertAlmostEqual(total, 4000000, places=2)
		self.assertAlmostEqual(sum(flt(row.invoice_portion) for row in contract.schedule), 100, places=2)

	def test_down_payment_row_is_due_on_the_contract_date(self):
		plan = _make_generated_payment_plan(self.suffix, down_payment_percent=20, tenure_months=3)
		contract_date = frappe.utils.getdate()
		contract = _make_sale_contract(
			self.unit, self.customer.name, plan.name, 1000000, contract_date=contract_date
		)

		self.assertEqual(contract.schedule[0].due_date, contract_date)
		self.assertAlmostEqual(flt(contract.schedule[0].payment_amount), 200000, places=2)

	def test_regenerates_on_every_draft_save(self):
		plan = _make_generated_payment_plan(self.suffix, down_payment_percent=20, tenure_months=3)
		contract = _make_sale_contract(self.unit, self.customer.name, plan.name, 1000000)
		self.assertEqual(len(contract.schedule), 4)

		contract.agreed_price = 2000000
		contract.save(ignore_permissions=True)
		self.assertEqual(len(contract.schedule), 4)
		self.assertAlmostEqual(flt(contract.schedule[0].payment_amount), 400000, places=2)

	def test_a_plan_with_no_generated_schedule_yet_is_rejected(self):
		custom_terms = frappe.new_doc("Payment Terms Template")
		custom_terms.template_name = f"Custom Terms {self.suffix}"
		custom_terms.append(
			"terms",
			{
				"description": "Full Payment",
				"invoice_portion": 100,
				"due_date_based_on": "Day(s) after invoice date",
				"credit_days": 0,
			},
		)
		custom_terms.insert(ignore_permissions=True)

		plan = _make_payment_plan(self.suffix, plan_type="Custom", payment_terms_template=custom_terms.name)
		# This one does have a template, so it should generate fine...
		contract = _make_sale_contract(self.unit, self.customer.name, plan.name, 1000000)
		self.assertEqual(len(contract.schedule), 1)

		# ...but a formulaic plan that was never told to generate yet has no
		# Payment Terms Template at all, and must be rejected rather than
		# silently producing an empty/wrong schedule.
		ungenerated_plan = _make_payment_plan(
			f"{self.suffix}-u", plan_type="Down-payment + Monthly", down_payment_percent=20, tenure_months=3
		)
		with self.assertRaises(frappe.ValidationError):
			_make_sale_contract(self.unit, self.customer.name, ungenerated_plan.name, 1000000)


class TestSubmitAndCancelFlow(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix)

	def test_submit_advances_the_unit_and_creates_a_revenue_contract(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 2500000)
		contract.submit()

		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Agreement Signed")

		contract.reload()
		self.assertTrue(contract.revenue_contract)
		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(revenue_contract.sale_contract, contract.name)
		self.assertEqual(flt(revenue_contract.transaction_price), 2500000)
		self.assertEqual(revenue_contract.status, "Pending Computation")

	def test_cancel_releases_the_unit_and_marks_the_revenue_contract_cancelled(self):
		contract = _make_sale_contract(self.unit, self.customer.name, self.plan.name, 2500000)
		contract.submit()
		contract.cancel()

		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")
		self.assertEqual(
			frappe.db.get_value("Revenue Contract", contract.revenue_contract, "status"), "Cancelled"
		)


class TestSignificantFinancingFlag(IntegrationTestCase):
	"""docs/PHASE5_PLAN.md 5c: a plain auto-suggested flag, not a computed
	discounting adjustment -- fires only when the contract's last scheduled
	payment and its building's project's expected completion differ by more
	than 12 months, and never guesses when either side is missing."""

	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.customer = _make_customer(self.suffix)
		self.plan = _make_generated_payment_plan(self.suffix, tenure_months=1)

	def _unit_in_a_project_completing_on(self, expected_completion):
		project = make_project(self.suffix, expected_completion=expected_completion)
		product = make_product(project.name, self.suffix)
		building = make_building(project.name, self.suffix)
		return make_unit(project.name, product.name, self.suffix, building=building.name)

	def test_fires_when_the_gap_exceeds_a_year(self):
		unit = self._unit_in_a_project_completing_on(frappe.utils.add_months(frappe.utils.today(), 18))
		contract = _make_sale_contract(unit, self.customer.name, self.plan.name, 1000000)
		contract.submit()

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(revenue_contract.significant_financing_flag, 1)

	def test_does_not_fire_for_a_near_term_completion(self):
		unit = self._unit_in_a_project_completing_on(frappe.utils.add_months(frappe.utils.today(), 2))
		contract = _make_sale_contract(unit, self.customer.name, self.plan.name, 1000000)
		contract.submit()

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(revenue_contract.significant_financing_flag, 0)

	def test_never_guesses_when_the_project_has_no_expected_completion(self):
		project = make_project(self.suffix)
		product = make_product(project.name, self.suffix)
		building = make_building(project.name, self.suffix)
		unit = make_unit(project.name, product.name, self.suffix, building=building.name)
		contract = _make_sale_contract(unit, self.customer.name, self.plan.name, 1000000)
		contract.submit()

		revenue_contract = frappe.get_doc("Revenue Contract", contract.revenue_contract)
		self.assertEqual(revenue_contract.significant_financing_flag, 0)
