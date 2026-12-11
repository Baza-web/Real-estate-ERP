"""Phase 7c: Group Dashboard -- the one whitelisted entry point the page's
JS calls, converting services.group_dashboard's LKR-native aggregates into
whatever currency the viewer picked. No per-project permission check the
way Project Dashboard needs (Phase 4a) -- this page is restricted at the
Page.roles level instead (Sales Manager/Accounts Manager/System Manager
only, not the scoped "Sales Executive" role), because its own aggregates
read across every project without User Permission filtering by design.
"""

import frappe
from frappe.utils import flt

from prime_estate.services import fx, group_dashboard


@frappe.whitelist()
def get_summary(currency: str = "LKR", months: int = 6) -> dict:
	months = int(months)

	def converted(value_lkr):
		return value_lkr if currency == "LKR" else fx.convert(value_lkr, currency)

	units = group_dashboard.units_sold_summary()
	revenue_ytd = group_dashboard.revenue_recognised_ytd()
	spend_vs_budget = group_dashboard.construction_spend_vs_budget()
	commission_outstanding = group_dashboard.commission_payable_outstanding()
	by_month = group_dashboard.revenue_vs_construction_by_month(months=months)
	sales_targets = group_dashboard.sales_targets_for_period()
	activity = group_dashboard.recent_activity()

	return {
		"currency": currency,
		"units_sold": units,
		"revenue_recognised_ytd": converted(revenue_ytd),
		"construction_spend": converted(spend_vs_budget["spend"]),
		"construction_budget": converted(spend_vs_budget["budget"]),
		"commission_payable_outstanding": converted(commission_outstanding),
		"by_month": [
			{
				"month": row["month"],
				"revenue": converted(row["revenue"]),
				"construction_spend": converted(row["construction_spend"]),
			}
			for row in by_month
		],
		"sales_targets": [
			{
				"sales_executive": row["sales_executive"],
				"target_amount": converted(flt(row["target_amount"])) if row["target_amount"] is not None else None,
				"actual_amount": converted(flt(row["actual_amount"])),
				"pct_of_target": row["pct_of_target"],
			}
			for row in sales_targets
		],
		"recent_activity": [
			{
				"doctype": row["doctype"],
				"name": row["name"],
				"activity_date": row["activity_date"],
				"amount": converted(flt(row["amount"])) if row["amount"] is not None else None,
				"status": row["status"],
			}
			for row in activity
		],
		"rate_unavailable": currency != "LKR" and fx.convert(1, currency) is None,
	}
