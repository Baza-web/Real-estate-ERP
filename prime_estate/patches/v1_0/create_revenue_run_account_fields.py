"""Phase 5d: the four Company accounts the Revenue Run posts Journal
Entries against, same lazy get-or-create pattern as
services.invoicing._get_or_create_contract_liability_account -- the Custom
Field (this patch) just makes somewhere to remember the account name once
services/revenue_run.py creates it on first use.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Company": [
				{
					"fieldname": "revenue_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Property Revenue Account",
					"insert_after": "contract_liability_account",
					"description": "Auto-created under Direct Income on first Revenue Run if unset.",
				},
				{
					"fieldname": "cost_of_sales_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Property Cost of Sales Account",
					"insert_after": "revenue_account",
					"description": "Auto-created under Direct Expenses on first Revenue Run if unset.",
				},
				{
					"fieldname": "construction_wip_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Construction Work in Progress Account",
					"insert_after": "cost_of_sales_account",
					"description": "Auto-created under Fixed Assets on first Revenue Run if unset.",
				},
				{
					"fieldname": "contract_asset_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Contract Asset Account",
					"insert_after": "construction_wip_account",
					"description": "Auto-created under Current Assets on first Revenue Run if unset.",
				},
			]
		},
		ignore_validate=True,
	)
