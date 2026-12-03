"""Rule: dated Sri Lanka config (VAT/SSCL/WHT/stamp duty, EPF/ETF/APIT,
foreign ownership rules, FX rates) is read only through the functions below
-- nothing in this app hard-codes a rate, and nothing reads the underlying
doctypes directly. "Dated" means effective_from: the active record for a
given date is whichever one has the latest effective_from on or before it.
"""

import frappe


def _latest(doctype: str, as_of, filters: dict | None = None) -> str | None:
	as_of = frappe.utils.getdate(as_of or frappe.utils.today())
	filters = dict(filters or {})
	filters["effective_from"] = ["<=", as_of]
	rows = frappe.get_all(doctype, filters=filters, fields=["name"], order_by="effective_from desc", limit=1)
	return rows[0].name if rows else None


def get_tax_setting(as_of=None):
	"""The LK Tax Setting active on `as_of` (default: today), or None if no
	record has an effective_from on or before that date."""
	name = _latest("LK Tax Setting", as_of)
	return frappe.get_doc("LK Tax Setting", name) if name else None


def get_payroll_setting(as_of=None):
	name = _latest("LK Payroll Setting", as_of)
	return frappe.get_doc("LK Payroll Setting", name) if name else None


def get_foreign_ownership_rule(as_of=None):
	name = _latest("Foreign Ownership Rule", as_of)
	return frappe.get_doc("Foreign Ownership Rule", name) if name else None


def get_fx_rate(currency: str, as_of=None):
	"""The FX Rate Source active for `currency` on `as_of`, or None."""
	name = _latest("FX Rate Source", as_of, filters={"currency": currency})
	return frappe.get_doc("FX Rate Source", name) if name else None
