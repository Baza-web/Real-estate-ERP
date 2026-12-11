"""Phase 6b: a flat ledger of every Commission Entry -- earned, paid and
outstanding read straight off the Status column (never a separate computed
"outstanding" total that could drift from it), filterable by partner or
status. Per-partner or per-project subtotals are left to the report
viewer's own Group By, same as Commitment Register leaves grouping to the
viewer rather than hard-coding one shape."""

import frappe
from frappe import _


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Channel Partner"), "fieldname": "channel_partner", "fieldtype": "Link", "options": "Channel Partner", "width": 160},
		{"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Development Project", "width": 150},
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Link", "options": "Property Unit", "width": 120},
		{"label": _("Sale Contract"), "fieldname": "sale_contract", "fieldtype": "Link", "options": "Sale Contract", "width": 150},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
		{"label": _("Basis Amount"), "fieldname": "basis_amount", "fieldtype": "Currency", "width": 140},
		{"label": _("Commission Amount"), "fieldname": "commission_amount", "fieldtype": "Currency", "width": 150},
		{"label": _("Approved On"), "fieldname": "approved_on", "fieldtype": "Date", "width": 100},
		{"label": _("Paid On"), "fieldname": "paid_on", "fieldtype": "Date", "width": 100},
	]


def get_data(filters) -> list:
	entry_filters = {}
	if filters.get("channel_partner"):
		entry_filters["channel_partner"] = filters.channel_partner
	if filters.get("status"):
		entry_filters["status"] = filters.status

	entries = frappe.get_all(
		"Commission Entry",
		filters=entry_filters,
		fields=[
			"name",
			"channel_partner",
			"unit",
			"sale_contract",
			"status",
			"basis_amount",
			"commission_amount",
			"approved_on",
			"paid_on",
		],
		order_by="channel_partner asc, creation asc",
	)
	if not entries:
		return []

	units = {e.unit for e in entries if e.unit}
	project_by_unit = (
		{
			row.name: row.project
			for row in frappe.get_all("Property Unit", filters={"name": ["in", list(units)]}, fields=["name", "project"])
		}
		if units
		else {}
	)

	for e in entries:
		e["project"] = project_by_unit.get(e.unit)
	return entries
