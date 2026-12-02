"""Sri Lanka foundation: dated settings, stamp duty, APIT, foreign-buyer rules, accounts, dimensions."""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.sri_lanka import accounts, rates


class TestSriLanka(IntegrationTestCase):
	def test_seed_data(self):
		self.assertEqual(frappe.db.count("LK District"), 25)
		tax = rates.get("LK Tax Setting")
		self.assertFalse(tax.verified)  # seeded values are never presented as confirmed
		self.assertIn("Unverified", tax.notes)
		self.assertEqual((tax.vat_rate, tax.sscl_rate), (18, 2.5))
		pay = rates.get("LK Payroll Setting")
		self.assertEqual((pay.epf_employee_rate, pay.epf_employer_rate, pay.etf_employer_rate), (8, 12, 3))

	def test_rates_pick_the_row_in_force_on_a_date(self):
		frappe.get_doc(
			{
				"doctype": "LK Tax Setting",
				"effective_from": "2031-01-01",
				"vat_rate": 20,
				"sscl_rate": 2.5,
				"stamp_duty_slabs": [{"up_to_amount": 0, "rate": 5}],
			}
		).insert()
		self.assertEqual(rates.get("LK Tax Setting", "2030-12-31").vat_rate, 18)
		self.assertEqual(rates.get("LK Tax Setting", "2031-01-01").vat_rate, 20)
		self.assertEqual(rates.get("LK Tax Setting", "2035-06-01").vat_rate, 20)
		with self.assertRaises(frappe.ValidationError):
			rates.get("LK Tax Setting", "2020-01-01")  # before any setting exists
		self.assertEqual(rates.stamp_duty(10_000_000, "2030-06-01"), 399_000)  # 3% of 100k + 4% of the rest
		self.assertEqual(rates.stamp_duty(50_000, "2030-06-01"), 1_500)
		self.assertEqual(rates.stamp_duty(10_000_000, "2031-06-01"), 500_000)

	def test_apit_uses_relief_and_slabs(self):
		frappe.get_doc(
			{
				"doctype": "LK Payroll Setting",
				"effective_from": "2031-01-01",
				"epf_employee_rate": 8,
				"epf_employer_rate": 12,
				"etf_employer_rate": 3,
				"apit_relief_monthly": 150_000,
				"apit_slabs": [{"up_to_monthly": 100_000, "rate": 6}, {"up_to_monthly": 0, "rate": 18}],
			}
		).insert()
		self.assertEqual(rates.apit(150_000, "2031-02-01"), 0)
		self.assertEqual(rates.apit(200_000, "2031-02-01"), 3_000)
		self.assertEqual(rates.apit(350_000, "2031-02-01"), 6_000 + 18_000)

	def test_foreign_buyer_rules(self):
		self.assertEqual(rates.foreign_buyer_check("Plot", False), (True, None))
		allowed, msg = rates.foreign_buyer_check("Plot", True)
		self.assertFalse(allowed)
		self.assertIn("lease", msg)
		allowed, msg = rates.foreign_buyer_check("Apartment", True)
		self.assertTrue(allowed)
		self.assertIn("inward", msg)

	def test_accounting_dimensions_exist_and_setup_is_idempotent(self):
		accounts.setup_dimensions()
		accounts.setup_dimensions()
		for doctype, fieldname in (("Property Unit", "property_unit"), ("Building", "building")):
			self.assertEqual(frappe.db.count("Accounting Dimension", {"document_type": doctype}), 1)
			for target in ("GL Entry", "Sales Invoice", "Payment Entry"):
				self.assertTrue(
					frappe.db.exists("Custom Field", {"dt": target, "fieldname": fieldname}),
					(target, fieldname),
				)

	def test_company_setup_adds_developer_accounts_and_tax_templates(self):
		if not frappe.db.exists("Warehouse Type", "Transit"):  # a bare test site hasn't run the setup wizard
			frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert()
		if not frappe.db.exists("Company", "_Test LK Developer"):
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": "_Test LK Developer",
					"abbr": "_TLD",
					"default_currency": "LKR",
					"country": "Sri Lanka",
				}
			).insert()
		first = accounts.setup_company("_Test LK Developer")
		second = accounts.setup_company("_Test LK Developer")
		self.assertEqual(first, second)
		self.assertEqual(set(first), set(accounts.DEVELOPER_ACCOUNTS))
		self.assertEqual(frappe.db.get_value("Account", first["Output VAT Payable"], "account_type"), "Tax")
		self.assertEqual(
			frappe.db.get_value("Account", first["Customer Advances (Contract Liability)"], "root_type"),
			"Liability",
		)
		tpl = frappe.get_doc(
			"Sales Taxes and Charges Template",
			{"company": "_Test LK Developer", "title": "Sri Lanka VAT 18%"},
		)
		self.assertEqual((tpl.taxes[0].rate, tpl.taxes[0].account_head), (18, first["Output VAT Payable"]))
		ours = {"company": "_Test LK Developer", "title": ["like", "Sri Lanka VAT%"]}
		self.assertEqual(
			frappe.db.count("Sales Taxes and Charges Template", ours), 2
		)  # no duplicates on re-run
