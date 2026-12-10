"""Phase 4a: scope a Sales Executive to specific Development Projects.

Does no filtering of its own -- Frappe's `User Permission` mechanism already
auto-filters every DocType in this app that links to Development Project
(Property Unit, Sale Contract, Site Visit, Unit Booking, Gallery Item,
Building, Project Product, Unit Price List), since none of those link
fields set `ignore_user_permissions`. This module is just a thin,
idempotent wrapper over frappe.permissions' own add/remove, exposed as the
single whitelisted entry point the "Manage Sales Access" button calls --
never let a caller touch User Permission rows directly.
"""

import frappe
from frappe import _


def _require_manager() -> None:
	if not frappe.has_permission("Development Project", "write", user=frappe.session.user):
		frappe.throw(_("Not permitted to manage sales access."), frappe.PermissionError)


@frappe.whitelist()
def grant(user: str, projects: list[str] | str) -> dict:
	"""Give `user` access to each Development Project in `projects` (a list,
	or a single name). Idempotent: a project the user already has is left
	alone, not duplicated."""
	_require_manager()
	projects = frappe.parse_json(projects) if isinstance(projects, str) and projects.startswith("[") else projects
	if isinstance(projects, str):
		projects = [projects]

	granted, already = [], []
	for project in projects:
		if not frappe.db.exists("Development Project", project):
			frappe.throw(_("Development Project {0} does not exist.").format(project))
		if frappe.db.exists(
			"User Permission", {"user": user, "allow": "Development Project", "for_value": project}
		):
			already.append(project)
			continue
		frappe.permissions.add_user_permission("Development Project", project, user)
		granted.append(project)

	return {"user": user, "granted": granted, "already_granted": already}


@frappe.whitelist()
def revoke(user: str, projects: list[str] | str) -> dict:
	"""Remove `user`'s access to each Development Project in `projects`.
	Revoking a project the user never had is a no-op, not an error."""
	_require_manager()
	projects = frappe.parse_json(projects) if isinstance(projects, str) and projects.startswith("[") else projects
	if isinstance(projects, str):
		projects = [projects]

	revoked = []
	for project in projects:
		if frappe.db.exists(
			"User Permission", {"user": user, "allow": "Development Project", "for_value": project}
		):
			frappe.permissions.remove_user_permission("Development Project", project, user)
			revoked.append(project)

	return {"user": user, "revoked": revoked}


@frappe.whitelist()
def list_grants(user: str | None = None) -> list[dict]:
	"""Every (user, project) grant that exists, or just `user`'s if given.
	Used by the "Manage Sales Access" dialog to show current state."""
	filters = {"allow": "Development Project"}
	if user:
		filters["user"] = user
	return frappe.get_all(
		"User Permission", filters=filters, fields=["user", "for_value as project"], order_by="user"
	)


@frappe.whitelist()
def projects_for_sales_executives() -> list[str]:
	"""Development Projects that have at least one Sales Executive grant --
	used by the Project Dashboard's project picker so a scoped user only
	ever sees projects they're actually granted, same list User Permission
	would already enforce on a direct fetch, but cheap to call upfront."""
	return frappe.get_all(
		"User Permission",
		filters={"allow": "Development Project", "user": frappe.session.user},
		pluck="for_value",
	)
