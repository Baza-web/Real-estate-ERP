"""Phase 6a: register Cost Code as an ERPNext Accounting Dimension, same
mechanism Phase 1 used for Property Unit/Building (patches/v1_0/
create_accounting_dimensions.py) -- so a Purchase Invoice Item/Journal Entry
Account line can carry a cost_code value and every GL Entry it produces
carries it through, letting services/construction.py read actual spend per
cost code straight off GL Entry with no manual filtering code.
"""

import frappe


def execute():
	if frappe.db.exists("Accounting Dimension", {"document_type": "Cost Code"}):
		return

	frappe.get_doc(
		{
			"doctype": "Accounting Dimension",
			"document_type": "Cost Code",
			"label": "Cost Code",
		}
	).insert(ignore_permissions=True)

	frappe.db.commit()
