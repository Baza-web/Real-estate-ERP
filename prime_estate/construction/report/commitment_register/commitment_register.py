"""docs/BUILD_PROMPT.md 4.7: "Report per project & cost code: Original budget
| Revisions | Current budget | Committed (open POs/subcontracts) | Actual
(GL) | Forecast to complete | Variance." This build has no separate open-
subcontract/PO stage (see services/construction.py's module docstring for
why) -- a Progress Claim posts straight to a Purchase Invoice, so there is
nothing distinct for a "Committed" figure to show. This report therefore
shows Original Budget / Revisions / Current Budget / Actual / Variance --
approximate but honest, not a guessed Committed number standing for a stage
that doesn't exist yet.
"""

import frappe
from frappe import _
from frappe.utils import getdate, today

from prime_estate.services import construction


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.get("building"):
		frappe.throw(_("Building is required."))

	as_of = getdate(filters.get("as_of_date") or today())
	return get_columns(), get_data(filters.building, as_of)


def get_columns():
	return [
		{"label": _("Cost Code"), "fieldname": "cost_code", "fieldtype": "Link", "options": "Cost Code", "width": 160},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 200},
		{"label": _("Original Budget"), "fieldname": "original_budget", "fieldtype": "Currency", "width": 150},
		{"label": _("Revisions"), "fieldname": "revisions", "fieldtype": "Currency", "width": 130},
		{"label": _("Current Budget"), "fieldname": "current_budget", "fieldtype": "Currency", "width": 150},
		{"label": _("Actual"), "fieldname": "actual", "fieldtype": "Currency", "width": 150},
		{"label": _("Variance"), "fieldname": "variance", "fieldtype": "Currency", "width": 150},
	]


def get_data(building: str, as_of) -> list:
	cost_codes = frappe.get_all(
		"Cost Code", filters={"building": building, "is_group": 0}, fields=["name", "code", "description"], order_by="code"
	)

	rows = []
	for cc in cost_codes:
		original = construction.boq_amount_for_cost_code(building, cc.name, as_of)
		revisions = construction.variation_total_for_cost_code(building, cc.name, as_of)
		current = original + revisions
		actual = construction.actual_for_cost_code(building, cc.name, as_of)

		if not (original or revisions or actual):
			continue

		rows.append(
			{
				"cost_code": cc.name,
				"description": cc.description,
				"original_budget": original,
				"revisions": revisions,
				"current_budget": current,
				"actual": actual,
				"variance": current - actual,
			}
		)
	return rows
