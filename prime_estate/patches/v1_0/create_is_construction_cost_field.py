"""Phase 5b: Account.is_construction_cost -- finance flags the real WIP/
labour/subcontract accounts a Revenue Run should sum as cost incurred to
date. An account for land or warehoused-but-unused materials is simply
never flagged, so services.revenue.cost_incurred_to_date() excludes it by
construction, not by inference. See services/revenue.py's module docstring.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Account": [
				{
					"fieldname": "is_construction_cost",
					"fieldtype": "Check",
					"label": "Is Construction Cost",
					"insert_after": "account_type",
					"description": (
						"Checked for a real WIP/labour/subcontract account whose GL postings"
						" count toward a Building's cost-incurred-to-date in the Revenue Run."
						" Leave unchecked for land and material-stock accounts."
					),
				}
			]
		},
		ignore_validate=True,
	)
