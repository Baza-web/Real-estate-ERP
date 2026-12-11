"""docs/PHASE4_PLAN.md 4b's test plan: live FX rate fetch + LKR conversion."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from prime_estate.services import fx


def _make_rate(currency: str, rate: float, effective_from, source="Manual"):
	name = f"{currency}-{effective_from}"
	if frappe.db.exists("FX Rate Source", name):
		frappe.delete_doc("FX Rate Source", name, force=True, ignore_permissions=True)
	doc = frappe.get_doc(
		{
			"doctype": "FX Rate Source",
			"currency": currency,
			"rate": rate,
			"effective_from": effective_from,
			"source": source,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


class TestConvert(IntegrationTestCase):
	def test_returns_none_for_a_currency_with_no_rate_fetched_yet(self):
		self.assertIsNone(fx.convert(100000, f"XYZ{frappe.generate_hash(length=4)}"))

	def test_lkr_to_lkr_is_a_no_op(self):
		self.assertEqual(fx.convert(100000, "LKR"), 100000)

	def test_converts_using_the_latest_rate_on_or_before_as_of(self):
		currency = f"USD-TEST-{frappe.generate_hash(length=6)}"
		frappe.get_doc({"doctype": "Currency", "currency_name": currency, "enabled": 1}).insert(
			ignore_permissions=True
		)
		_make_rate(currency, 330.0, today())
		self.assertAlmostEqual(fx.convert(33000, currency), 100.0)

	def test_ignores_a_rate_effective_in_the_future(self):
		currency = f"EUR-TEST-{frappe.generate_hash(length=6)}"
		frappe.get_doc({"doctype": "Currency", "currency_name": currency, "enabled": 1}).insert(
			ignore_permissions=True
		)
		_make_rate(currency, 300.0, add_days(today(), -1))
		_make_rate(currency, 999.0, add_days(today(), 10))
		self.assertAlmostEqual(fx.convert(30000, currency), 100.0)


class TestRefreshRates(IntegrationTestCase):
	def setUp(self):
		for currency in ("USD", "EUR", "GBP", "AUD"):
			name = f"{currency}-{today()}"
			if frappe.db.exists("FX Rate Source", name):
				frappe.delete_doc("FX Rate Source", name, force=True, ignore_permissions=True)

	def _mocked_response(self, **rates):
		return {"result": "success", "rates": rates}

	def test_writes_one_api_sourced_row_per_currency(self):
		with patch(
			"frappe.integrations.utils.make_get_request",
			return_value=self._mocked_response(USD=0.003, EUR=0.0028, GBP=0.0023, AUD=0.0046),
		):
			result = fx.refresh_rates()

		self.assertEqual(set(result["updated"]), {"USD", "EUR", "GBP", "AUD"})
		self.assertEqual(result["skipped"], [])
		doc = frappe.get_doc("FX Rate Source", f"USD-{today()}")
		self.assertEqual(doc.source, "API")
		self.assertAlmostEqual(doc.rate, round(1 / 0.003, 4))

	def test_is_idempotent_for_the_same_day(self):
		with patch(
			"frappe.integrations.utils.make_get_request",
			return_value=self._mocked_response(USD=0.003),
		):
			fx.refresh_rates(["USD"])
			fx.refresh_rates(["USD"])

		count = frappe.db.count("FX Rate Source", {"currency": "USD", "effective_from": today()})
		self.assertEqual(count, 1)

	def test_skips_a_currency_missing_from_the_response(self):
		with patch(
			"frappe.integrations.utils.make_get_request",
			return_value=self._mocked_response(USD=0.003),
		):
			result = fx.refresh_rates(["USD", "EUR"])

		self.assertEqual(result["updated"], ["USD"])
		self.assertEqual(result["skipped"], ["EUR"])

	def test_throws_when_the_api_does_not_report_success(self):
		with patch(
			"frappe.integrations.utils.make_get_request",
			return_value={"result": "error"},
		):
			with self.assertRaises(frappe.ValidationError):
				fx.refresh_rates(["USD"])
