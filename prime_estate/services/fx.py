"""Phase 4b: live FX rates for the LKR<->foreign-currency conversions the
Project Dashboard (4c) needs.

Frankfurter (ECB reference rates) was the first candidate -- free, no key --
but ECB simply doesn't publish a rate for LKR at all, so it can never answer
the question this app actually needs answered. open.er-api.com does cover
LKR, is also free/no-key/no-rate-limit, and is updated daily from a published
open-data exchange-rate set -- see docs/PHASE4_PLAN.md 4b for why this
isn't literally "scraped from Google".

Writes go through FX Rate Source (Phase 1) exactly like a hand-entered rate
would -- source="API" is the only difference -- and every read goes through
services.sri_lanka.rates.get_fx_rate(), never straight at the doctype, same
"dated config is read through a lookup" rule as tax/payroll settings.
"""

import frappe
import frappe.integrations.utils
from frappe import _
from frappe.utils import flt, getdate

from prime_estate.sri_lanka import rates

API_URL = "https://open.er-api.com/v6/latest/LKR"
DEFAULT_CURRENCIES = ("USD", "EUR", "GBP", "AUD")


@frappe.whitelist()
def refresh_rates(currencies: list[str] | str | None = None) -> dict:
	"""Fetch today's LKR-per-unit rate for each of `currencies` (default
	DEFAULT_CURRENCIES) and write it to FX Rate Source with source="API".
	Idempotent for the day: re-running updates today's row in place rather
	than inserting a second one for the same currency/effective_from."""
	currencies = frappe.parse_json(currencies) if isinstance(currencies, str) and currencies.startswith("[") else currencies
	currencies = list(currencies) if currencies else list(DEFAULT_CURRENCIES)

	response = frappe.integrations.utils.make_get_request(API_URL)
	if response.get("result") != "success":
		frappe.throw(_("FX rate API did not return a successful result."))

	foreign_per_lkr = response.get("rates") or {}
	today = getdate()
	updated, skipped = [], []

	for currency in currencies:
		rate_of_lkr = flt(foreign_per_lkr.get(currency))
		if not rate_of_lkr:
			skipped.append(currency)
			continue

		lkr_per_unit = round(1 / rate_of_lkr, 4)
		name = f"{currency}-{today}"
		if frappe.db.exists("FX Rate Source", name):
			doc = frappe.get_doc("FX Rate Source", name)
			doc.rate = lkr_per_unit
			doc.source = "API"
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{
					"doctype": "FX Rate Source",
					"currency": currency,
					"rate": lkr_per_unit,
					"effective_from": today,
					"source": "API",
				}
			).insert(ignore_permissions=True)
		updated.append(currency)

	return {"updated": updated, "skipped": skipped}


def convert(amount_lkr, to_currency: str, as_of=None):
	"""Convert an LKR amount to `to_currency` using the latest FX Rate Source
	on or before `as_of` (default today). Returns None -- never a guessed
	number -- if no rate has been fetched/entered for that currency yet."""
	if to_currency == "LKR":
		return flt(amount_lkr)

	rate_doc = rates.get_fx_rate(to_currency, as_of)
	if not rate_doc or not rate_doc.rate:
		return None
	return flt(amount_lkr) / flt(rate_doc.rate)
