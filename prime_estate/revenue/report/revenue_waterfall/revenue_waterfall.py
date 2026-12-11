"""docs/PHASE5_PLAN.md 5e: "Revenue recognised by building by month" -- a
straight read off every submitted Revenue Run's lines, no new computation."""

import frappe
from frappe import _


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Building"), "fieldname": "building", "fieldtype": "Link", "options": "Building", "width": 220},
		{"label": _("Month"), "fieldname": "month", "fieldtype": "Data", "width": 100},
		{"label": _("Revenue Recognised"), "fieldname": "revenue_recognised", "fieldtype": "Currency", "width": 160},
		{
			"label": _("Cost of Sales Recognised"),
			"fieldname": "cost_of_sales_recognised",
			"fieldtype": "Currency",
			"width": 180,
		},
		{"label": _("Gross Profit"), "fieldname": "gross_profit", "fieldtype": "Currency", "width": 140},
	]


def get_data(filters):
	conditions = ["rr.docstatus = 1"]
	values = {}
	if filters.get("building"):
		conditions.append("rr.building = %(building)s")
		values["building"] = filters["building"]

	rows = frappe.db.sql(
		f"""
		select
			rr.building as building,
			date_format(rr.period_end_date, '%%Y-%%m') as month,
			sum(rrl.revenue_this_period) as revenue_recognised,
			sum(rrl.cost_of_sales_this_period) as cost_of_sales_recognised
		from `tabRevenue Run` rr
		inner join `tabRevenue Run Line` rrl on rrl.parent = rr.name
		where {" and ".join(conditions)}
		group by rr.building, date_format(rr.period_end_date, '%%Y-%%m')
		order by rr.building, month
		""",
		values,
		as_dict=True,
	)
	for row in rows:
		row["gross_profit"] = (row["revenue_recognised"] or 0) - (row["cost_of_sales_recognised"] or 0)
	return rows
