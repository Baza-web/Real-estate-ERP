"""docs/PHASE5_PLAN.md 5e: "current balance per contract, signed (asset vs
liability) and grouped by building" -- invoiced_to_date (live, as of the
filter date) minus the contract's own cumulative_revenue_recognized (as of
its last submitted Revenue Run); no new computation, reusing
services.revenue_run.invoiced_to_date()."""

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
		{"label": _("Transaction Price"), "fieldname": "transaction_price", "fieldtype": "Currency", "width": 150},
		{"label": _("Invoiced to Date"), "fieldname": "invoiced_to_date", "fieldtype": "Currency", "width": 150},
		{
			"label": _("Cumulative Revenue Recognised"),
			"fieldname": "cumulative_revenue_recognized",
			"fieldtype": "Currency",
			"width": 200,
		},
		{"label": _("Balance"), "fieldname": "balance", "fieldtype": "Currency", "width": 150},
		{"label": _("Classification"), "fieldname": "classification", "fieldtype": "Data", "width": 150},
	]


def get_data(filters, as_of):
	conditions = {"status": ["!=", "Cancelled"]}
	if filters.get("building"):
		conditions["building"] = filters["building"]

	contracts = frappe.get_all(
		"Revenue Contract",
		filters=conditions,
		fields=["name", "building", "unit", "sale_contract", "transaction_price", "cumulative_revenue_recognized"],
		order_by="building, name",
	)

	rows = []
	for contract in contracts:
		invoiced = revenue_run.invoiced_to_date(contract.sale_contract, as_of)
		balance = invoiced - flt(contract.cumulative_revenue_recognized)
		if balance > 0:
			classification = _("Contract Liability")
		elif balance < 0:
			classification = _("Contract Asset")
		else:
			classification = ""

		rows.append(
			{
				"name": contract.name,
				"building": contract.building,
				"unit": contract.unit,
				"transaction_price": contract.transaction_price,
				"invoiced_to_date": invoiced,
				"cumulative_revenue_recognized": contract.cumulative_revenue_recognized,
				"balance": balance,
				"classification": classification,
			}
		)
	return rows
