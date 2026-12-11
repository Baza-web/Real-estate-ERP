"""Phase 6b: the two Company accounts a Commission Entry's mark_paid() JE
posts against, same lazy get-or-create pattern as
services.invoicing._get_or_create_contract_liability_account and
patches/v1_0/create_construction_account_fields.py -- the Custom Field
(this patch) just makes somewhere to remember the account name once
services/commission.py creates it on first use.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Company": [
				{
					"fieldname": "commission_expense_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Channel Partner Commission Expense Account",
					"insert_after": "contractor_advance_account",
					"description": "Auto-created under Expenses the first time a Commission Entry is marked Paid, if unset.",
				},
				{
					"fieldname": "commission_payable_account",
					"fieldtype": "Link",
					"options": "Account",
					"label": "Commission Payable Account",
					"insert_after": "commission_expense_account",
					"description": "Auto-created under Current Liabilities the first time a Commission Entry is marked Paid, if unset.",
				},
			]
		},
		ignore_validate=True,
	)
