"""Phase 1 scaffolding only: register Property Unit and Building as ERPNext
Accounting Dimensions so every GL Entry (and other registered accounting
doctype) can carry a property_unit/building Link once Phase 2 starts posting
real money against units. Nothing here posts to the GL -- that's Phase 2+.
"""

import frappe


def execute():
	for document_type in ("Property Unit", "Building"):
		if frappe.db.exists("Accounting Dimension", {"document_type": document_type}):
			continue
		frappe.get_doc(
			{
				"doctype": "Accounting Dimension",
				"document_type": document_type,
				"label": document_type,
			}
		).insert(ignore_permissions=True)

	frappe.db.commit()
