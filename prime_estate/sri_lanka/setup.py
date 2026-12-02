"""Seed data for the Sri Lanka module: districts and starting (unverified) settings."""

import frappe

DISTRICTS = {
	"Western": ["Colombo", "Gampaha", "Kalutara"],
	"Central": ["Kandy", "Matale", "Nuwara Eliya"],
	"Southern": ["Galle", "Matara", "Hambantota"],
	"Northern": ["Jaffna", "Kilinochchi", "Mannar", "Mullaitivu", "Vavuniya"],
	"Eastern": ["Ampara", "Batticaloa", "Trincomalee"],
	"North Western": ["Kurunegala", "Puttalam"],
	"North Central": ["Anuradhapura", "Polonnaruwa"],
	"Uva": ["Badulla", "Monaragala"],
	"Sabaragamuwa": ["Kegalle", "Ratnapura"],
}
TAX_NOTE = (
	"Unverified starting values from desk research (Dec 2026): confirm every figure with a Sri Lankan "
	"tax adviser, then tick Verified. Add a new dated row when a rate changes; never edit history."
)
SEED_DATE = "2026-07-01"


def seed():
	for province, names in DISTRICTS.items():
		for name in names:
			if not frappe.db.exists("LK District", name):
				frappe.get_doc(
					{"doctype": "LK District", "district_name": name, "province": province}
				).insert(ignore_permissions=True)
	if not frappe.db.count("LK Tax Setting"):
		frappe.get_doc(
			{
				"doctype": "LK Tax Setting",
				"effective_from": SEED_DATE,
				"notes": TAX_NOTE,
				"vat_rate": 18,
				"vat_threshold_annual": 60_000_000,
				"vat_threshold_quarter": 15_000_000,
				"sscl_rate": 2.5,
				"sscl_threshold_annual": 36_000_000,
				"stamp_duty_slabs": [{"up_to_amount": 100_000, "rate": 3}, {"up_to_amount": 0, "rate": 4}],
			}
		).insert(ignore_permissions=True)
	if not frappe.db.count("LK Payroll Setting"):
		frappe.get_doc(
			{
				"doctype": "LK Payroll Setting",
				"effective_from": SEED_DATE,
				"notes": TAX_NOTE,
				"epf_employee_rate": 8,
				"epf_employer_rate": 12,
				"etf_employer_rate": 3,
				"apit_relief_monthly": 150_000,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.count("Foreign Ownership Rule"):
		frappe.get_doc(
			{
				"doctype": "Foreign Ownership Rule",
				"effective_from": SEED_DATE,
				"notes": "Unverified starting rules from desk research (Dec 2026): confirm with a Sri Lankan lawyer, then tick Verified.",
				"block_freehold_land": 1,
				"foreign_company_threshold": 50,
				"allow_condominium": 1,
				"require_inward_remittance": 1,
				"max_land_lease_years": 99,
				"visa_tiers": [
					{
						"location": "Urban",
						"buyer_type": "Individual",
						"min_investment_usd": 200_000,
						"visa_years": 10,
					},
					{
						"location": "Urban",
						"buyer_type": "Individual",
						"min_investment_usd": 150_000,
						"visa_years": 5,
					},
					{
						"location": "Suburban",
						"buyer_type": "Individual",
						"min_investment_usd": 75_000,
						"visa_years": 5,
					},
					{
						"location": "Any",
						"buyer_type": "Company",
						"min_investment_usd": 500_000,
						"visa_years": 5,
					},
				],
			}
		).insert(ignore_permissions=True)
