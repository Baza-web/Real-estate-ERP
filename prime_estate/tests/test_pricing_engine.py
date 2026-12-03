"""docs/PHASE2_PLAN.md's 2a test plan: the Section 4.3 formula, the
no-Active-list fallback, bulk re-price preview-vs-apply, the discount
approval threshold, and Active-transition scoping."""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import pricing
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


def _make_price_list(project: str, rules: list[dict], *, activate=True):
	doc = frappe.get_doc(
		{
			"doctype": "Unit Price List",
			"project": project,
			"effective_from": frappe.utils.getdate(),
			"rules": rules,
		}
	)
	doc.insert(ignore_permissions=True)
	if activate:
		pricing.transition_list(doc.name, "Pending Approval")
		pricing.transition_list(doc.name, "Active")
	return doc


def _rule(project_product: str, **kwargs):
	defaults = dict(
		project_product=project_product,
		rate_basis="Per Sq Ft",
		base_rate=10000,
		start_floor=1,
		floor_rise_amount=0,
		premium_sea=0,
		premium_lake=0,
		premium_park=0,
		premium_road=0,
		premium_city=0,
		corner_premium=0,
		parking_slot_rate=0,
		phase_escalation_after_percent_sold=0,
		phase_escalation_percent=0,
	)
	return {**defaults, **kwargs}


class TestComputePrice(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def test_matches_the_formula_component_by_component(self):
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		_make_price_list(
			project.name,
			[
				_rule(
					product.name,
					start_floor=2,
					floor_rise_amount=25000,
					premium_sea=1000000,
					corner_premium=500000,
					parking_slot_rate=100000,
				)
			],
		)
		unit = make_unit(
			project.name,
			product.name,
			suffix,
			area_carpet=1000,
			floor_no=5,
			view_tags="sea, park",
			is_corner=1,
			parking_slots=2,
		)
		unit.reload()

		# base 10000*1000=10,000,000; floor rise 25000*(5-2)=75,000;
		# sea premium 1,000,000 (park has no rule, so 0); corner 500,000;
		# parking 100,000*2=200,000. No escalation configured.
		self.assertEqual(unit.list_price, 10_000_000 + 75_000 + 1_000_000 + 500_000 + 200_000)

	def test_phase_escalation_applies_once_the_sold_threshold_is_crossed(self):
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		# Price list left Draft: compute_price() is called directly below, so
		# no Property Unit.validate() side effects need to be ordered around.
		price_list = _make_price_list(
			project.name,
			[_rule(product.name, phase_escalation_after_percent_sold=50, phase_escalation_percent=10)],
			activate=False,
		)
		# 1 of 2 units (50%) booked -- at/over the threshold.
		make_unit(project.name, product.name, f"{suffix}-sold", area_carpet=100, status="Booked")
		unit = make_unit(project.name, product.name, f"{suffix}-avail", area_carpet=100, status="Available")

		totals = pricing.compute_price(unit.name, price_list.name)
		self.assertEqual(totals["subtotal"], 100 * 10000 * 1.10)

	def test_a_unit_with_no_active_price_list_keeps_its_existing_list_price(self):
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		unit = make_unit(project.name, product.name, suffix, list_price=1_234_567)
		self.assertEqual(unit.list_price, 1_234_567)

		unit.description = "forces a re-save"
		unit.save()
		self.assertEqual(unit.list_price, 1_234_567)


class TestBulkReprice(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def test_preview_does_not_write_until_apply(self):
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		_make_price_list(project.name, [_rule(product.name)])
		unit = make_unit(project.name, product.name, suffix, area_carpet=100, list_price=1)
		unit.reload()
		computed_price = unit.list_price
		# Force it back out of sync, as if the rule changed after the unit's
		# own last save.
		frappe.db.set_value("Property Unit", unit.name, "list_price", 1, update_modified=False)

		preview = pricing.bulk_reprice(project.name, apply=False)
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "list_price"), 1)
		row = next(r for r in preview if r["unit"] == unit.name)
		self.assertEqual(row["old_price"], 1)
		self.assertEqual(row["new_price"], computed_price)

		pricing.bulk_reprice(project.name, apply=True)
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "list_price"), computed_price)

	def test_activating_a_price_list_only_recomputes_its_own_project(self):
		suffix_a = frappe.generate_hash(length=8)
		suffix_b = frappe.generate_hash(length=8)
		project_a = make_project(suffix_a)
		project_b = make_project(suffix_b)
		product_a = make_product(project_a.name, suffix_a)
		product_b = make_product(project_b.name, suffix_b)

		unit_b = make_unit(project_b.name, product_b.name, suffix_b, area_carpet=100, list_price=42)

		_make_price_list(project_a.name, [_rule(product_a.name)])

		self.assertEqual(frappe.db.get_value("Property Unit", unit_b.name, "list_price"), 42)


class TestUnitPriceQuoteApproval(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def _quote_for(self, suffix, *, discount_amount):
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		_make_price_list(project.name, [_rule(product.name)])
		unit = make_unit(project.name, product.name, suffix, area_carpet=1000)  # subtotal = 10,000,000
		quote = frappe.get_doc(
			{
				"doctype": "Unit Price Quote",
				"unit": unit.name,
				"discount_amount": discount_amount,
			}
		)
		quote.insert(ignore_permissions=True)
		return quote

	def test_a_discount_within_threshold_can_be_approved_directly(self):
		# 5% of a 10,000,000 subtotal = 500,000 -- exactly at the threshold.
		quote = self._quote_for(frappe.generate_hash(length=8), discount_amount=500_000)
		pricing.transition_quote(quote.name, "Approved")
		quote.reload()
		self.assertEqual(quote.workflow_state, "Approved")
		self.assertEqual(quote.final_price, 9_500_000)

	def test_a_discount_above_threshold_is_rejected_without_pending_approval(self):
		quote = self._quote_for(frappe.generate_hash(length=8), discount_amount=600_000)
		with self.assertRaises(frappe.ValidationError):
			pricing.transition_quote(quote.name, "Approved")

	def test_a_discount_above_threshold_can_be_approved_after_pending_approval(self):
		quote = self._quote_for(frappe.generate_hash(length=8), discount_amount=600_000)
		pricing.transition_quote(quote.name, "Pending Approval")
		pricing.transition_quote(quote.name, "Approved")
		quote.reload()
		self.assertEqual(quote.workflow_state, "Approved")
