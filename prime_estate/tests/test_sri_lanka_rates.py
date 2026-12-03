import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.sri_lanka import rates
from prime_estate.tests import ensure_test_company, make_project


def _make_tax_setting(effective_from, vat_rate):
	doc = frappe.new_doc("LK Tax Setting")
	doc.effective_from = effective_from
	doc.vat_rate = vat_rate
	doc.insert(ignore_permissions=True)
	return doc


def _make_foreign_ownership_rule(effective_from, block_freehold=1):
	doc = frappe.new_doc("Foreign Ownership Rule")
	doc.effective_from = effective_from
	doc.block_freehold_land_to_foreigners = block_freehold
	doc.insert(ignore_permissions=True)
	return doc


class TestSriLankaRates(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def test_get_tax_setting_picks_the_latest_record_on_or_before_the_date(self):
		# Dates deliberately outside demo.py's 2024-01-01 seed (effective_from
		# is globally unique) so this doesn't collide with real demo data.
		_make_tax_setting("1990-01-01", 8)
		_make_tax_setting("1995-01-01", 18)

		self.assertEqual(rates.get_tax_setting("1994-06-01").vat_rate, 8)
		self.assertEqual(rates.get_tax_setting("1996-06-01").vat_rate, 18)
		self.assertEqual(rates.get_tax_setting("1989-01-01"), None)

	def test_get_tax_setting_never_returns_a_future_dated_record(self):
		_make_tax_setting("2099-01-01", 99)
		self.assertIsNone(rates.get_tax_setting("2020-01-01"))

	def test_foreign_ownership_rule_blocks_freehold_land_project(self):
		_make_foreign_ownership_rule("2020-01-01", block_freehold=1)

		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix, project_type="Land", foreign_buyer_eligible=1)

		self.assertEqual(project.foreign_buyer_eligible, 0)
		self.assertTrue(project.foreign_buyer_notes)

	def test_foreign_ownership_rule_does_not_touch_non_land_projects(self):
		_make_foreign_ownership_rule("2020-03-01", block_freehold=1)

		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix, project_type="Apartment", foreign_buyer_eligible=1)

		self.assertEqual(project.foreign_buyer_eligible, 1)
