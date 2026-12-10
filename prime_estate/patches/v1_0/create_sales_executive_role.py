"""Phase 4a: a restricted desk role for sales staff who should only see the
specific Development Projects an admin has granted them, never the whole
portfolio. The role itself has to exist before any DocType JSON can
reference it in its `permissions` list (migrate would otherwise fail with
an unknown role) -- this patch creates it once, idempotently.

Project-level scoping is NOT done here: it's per-user, created on demand by
services.sales_access.grant() via frappe.permissions.add_user_permission().
"""

import frappe


def execute():
	if frappe.db.exists("Role", "Sales Executive"):
		return

	frappe.get_doc(
		{
			"doctype": "Role",
			"role_name": "Sales Executive",
			"desk_access": 1,
		}
	).insert(ignore_permissions=True)

	frappe.db.commit()
