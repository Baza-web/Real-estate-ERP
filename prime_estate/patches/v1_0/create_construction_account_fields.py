"""Phase 6a: the two Company accounts a Progress Claim's retention/advance
JE posts against, same lazy get-or-create pattern as
services.invoicing._get_or_create_contract_liability_account and
patches/v1_0/create_revenue_run_account_fields.py -- the Custom Field (this
patch) just makes somewhere to remember the account name once
services/construction.py creates it on first use.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Company": [
				{
					"fieldname": "retention_payable_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Retention Payable Account",
					"insert_after": "contract_asset_account",
					"description": "Auto-created under Current Liabilities on first Progress Claim if unset.",
				},
				{
					"fieldname": "contractor_advance_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Advance to Contractors Account",
					"insert_after": "retention_payable_account",
					"description": "Auto-created under Current Assets on first Progress Claim with an advance recovery if unset.",
				},
			]
		},
		ignore_validate=True,
	)
