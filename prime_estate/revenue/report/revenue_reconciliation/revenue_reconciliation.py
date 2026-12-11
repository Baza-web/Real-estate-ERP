"""docs/PHASE5_PLAN.md 5e: per contract, invoiced to date, collected to date
(from Sales Invoice/Payment Entry allocations services.invoicing.py already
tracks via Sales Invoice.outstanding_amount), revenue recognised to date, and
the three deltas side by side -- no new computation."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from prime_estate.services import revenue_run


def execute(filters=None):
	filters = frappe._dict(filters or {})
	as_of = getdate(filters.get("as_of_date") or today())
	return get_columns(), get_data(filters, as_of)


def get_columns():
	return [
		{"label": _("Revenue Contract"), "fieldname": "name", "fieldtype": "Link", "options": "Revenue Contract", "width": 160},
		{"label": _("Building"), "fieldname": "building", "fieldtype": "Link", "options": "Building", "width": 200},
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Link", "options": "Property Unit", "width": 160},
		{"label": _("Invoiced to Date"), "fieldname": "invoiced_to_date", "fieldtype": "Currency", "width": 150},
		{"label": _("Collected to Date"), "fieldname": "collected_to_date", "fieldtype": "Currency", "width": 150},
		{
			"label": _("Revenue Recognised to Date"),
			"fieldname": "revenue_recognized_to_date",
			"fieldtype": "Currency",
			"width": 190,
		},
		{"label": _("Invoiced - Collected"), "fieldname": "invoiced_less_collected", "fieldtype": "Currency", "width": 170},
		{"label": _("Invoiced - Recognised"), "fieldname": "invoiced_less_recognized", "fieldtype": "Currency", "width": 170},
		{"label": _("Collected - Recognised"), "fieldname": "collected_less_recognized", "fieldtype": "Currency", "width": 180},
	]


def _collected_to_date(sale_contract: str, as_of) -> float:
	rows = frappe.get_all(
		"Sales Invoice",
		filters={"sale_contract": sale_contract, "docstatus": 1, "posting_date": ["<=", as_of]},
		fields=["grand_total", "outstanding_amount"],
	)
	return flt(sum(flt(r.grand_total) - flt(r.outstanding_amount) for r in rows))


def get_data(filters, as_of):
	conditions = {"status": ["!=", "Cancelled"]}
	if filters.get("building"):
		conditions["building"] = filters["building"]

	contracts = frappe.get_all(
		"Revenue Contract",
		filters=conditions,
		fields=["name", "building", "unit", "sale_contract", "cumulative_revenue_recognized"],
		order_by="building, name",
	)

	rows = []
	for contract in contracts:
		invoiced = revenue_run.invoiced_to_date(contract.sale_contract, as_of)
		collected = _collected_to_date(contract.sale_contract, as_of)
		recognized = flt(contract.cumulative_revenue_recognized)

		rows.append(
			{
				"name": contract.name,
				"building": contract.building,
				"unit": contract.unit,
				"invoiced_to_date": invoiced,
				"collected_to_date": collected,
				"revenue_recognized_to_date": recognized,
				"invoiced_less_collected": invoiced - collected,
				"invoiced_less_recognized": invoiced - recognized,
				"collected_less_recognized": collected - recognized,
			}
		)
	return rows
