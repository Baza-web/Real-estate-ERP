"""Phase 6c: one row per Sales Target record, each showing its executive's
actual performance for that same (period, project) alongside it --
services.sales_kpis.actual_for_period() is the single source of truth for
the comparison, so this report never recomputes it differently. No total
row: summing target/actual amounts across different executives and
periods would not be a meaningful figure."""

import frappe
from frappe import _

from prime_estate.services import sales_kpis


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Sales Executive"), "fieldname": "sales_executive", "fieldtype": "Link", "options": "User", "width": 160},
		{"label": _("Period"), "fieldname": "period", "fieldtype": "Data", "width": 90},
		{"label": _("Project"), "fieldname": "project_label", "fieldtype": "Data", "width": 150},
		{"label": _("Target Amount"), "fieldname": "target_amount", "fieldtype": "Currency", "width": 140},
		{"label": _("Actual Amount"), "fieldname": "actual_amount", "fieldtype": "Currency", "width": 140},
		{"label": _("Target Units"), "fieldname": "target_units", "fieldtype": "Int", "width": 100},
		{"label": _("Actual Units"), "fieldname": "actual_units", "fieldtype": "Int", "width": 100},
		{"label": _("% of Target"), "fieldname": "pct_of_target", "fieldtype": "Percent", "width": 100},
	]


def get_data(filters) -> list:
	target_filters = {}
	if filters.get("sales_executive"):
		target_filters["sales_executive"] = filters.sales_executive
	if filters.get("period"):
		target_filters["period"] = filters.period
	if filters.get("development_project"):
		target_filters["development_project"] = filters.development_project

	targets = frappe.get_all(
		"Sales Target",
		filters=target_filters,
		fields=["sales_executive", "period", "development_project"],
		order_by="period desc, sales_executive asc",
	)

	rows = []
	for target in targets:
		kpis = sales_kpis.actual_for_period(
			target.sales_executive, target.period, target.development_project or None
		)
		rows.append(
			{
				"sales_executive": target.sales_executive,
				"period": target.period,
				"project_label": target.development_project or _("All Projects"),
				**kpis,
			}
		)
	return rows
