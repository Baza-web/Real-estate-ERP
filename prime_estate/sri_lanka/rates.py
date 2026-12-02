"""Dated Sri Lankan settings. Nothing here hard-codes a rate: values live in LK Tax Setting,
LK Payroll Setting and Foreign Ownership Rule, each with an `effective_from` date."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

SETTINGS = ("LK Tax Setting", "LK Payroll Setting", "Foreign Ownership Rule")


def get(setting, on_date=None):
	"""Return the row of `setting` in force on `on_date` (default today)."""
	if setting not in SETTINGS:
		frappe.throw(_("Unknown setting {0}").format(setting))
	on_date = getdate(on_date or today())
	name = frappe.get_all(
		setting,
		filters={"effective_from": ["<=", on_date]},
		order_by="effective_from desc",
		limit=1,
		pluck="name",
	)
	if not name:
		frappe.throw(_("No {0} is in force on {1}.").format(setting, on_date))
	return frappe.get_cached_doc(setting, name[0])


def stamp_duty(amount, on_date=None):
	"""Stamp duty on a property transfer, from the slabs in force (each slab taxes its own band)."""
	amount, duty, floor = flt(amount), 0.0, 0.0
	slabs = sorted(
		get("LK Tax Setting", on_date).stamp_duty_slabs, key=lambda s: flt(s.up_to_amount) or float("inf")
	)
	for slab in slabs:
		ceiling = flt(slab.up_to_amount) or float("inf")
		if amount > floor:
			duty += (min(amount, ceiling) - floor) * flt(slab.rate) / 100
		floor = ceiling
	return round(duty, 2)


def apit(monthly_income, on_date=None):
	"""Monthly APIT from the relief and slabs in force."""
	setting = get("LK Payroll Setting", on_date)
	taxable, tax, floor = max(0.0, flt(monthly_income) - flt(setting.apit_relief_monthly)), 0.0, 0.0
	for slab in sorted(setting.apit_slabs, key=lambda s: flt(s.up_to_monthly) or float("inf")):
		ceiling = flt(slab.up_to_monthly) or float("inf")
		if taxable > floor:
			tax += (min(taxable, ceiling) - floor) * flt(slab.rate) / 100
		floor = ceiling
	return round(tax, 2)


def foreign_buyer_check(category, is_foreign, on_date=None):
	"""Return (allowed, message) for a buyer and product category under the rule in force."""
	if not is_foreign:
		return True, None
	rule = get("Foreign Ownership Rule", on_date)
	if category == "Plot" and rule.block_freehold_land:
		return False, _(
			"Freehold land can't be sold to foreign buyers. A lease of up to {0} years is possible."
		).format(rule.max_land_lease_years)
	if category == "Apartment":
		if not rule.allow_condominium:
			return False, _("Condominium sales to foreign buyers are not allowed.")
		if rule.require_inward_remittance:
			return True, _(
				"The full price must be paid by inward foreign remittance before the deed is signed."
			)
	if category in ("House", "Villa") and rule.block_freehold_land:
		return False, _("Houses on freehold land can't be sold to foreign buyers.")
	return True, None
