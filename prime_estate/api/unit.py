"""Whitelisted unit status actions. These are the only way to change a unit's status."""

import frappe

from prime_estate.services import unit_status


@frappe.whitelist()
def allowed_actions(unit):
	frappe.has_permission("Property Unit", "read", unit, throw=True)
	return unit_status.allowed_actions(unit)


@frappe.whitelist(methods=["POST"])
def act(unit, action, reason=None, held_for=None, hours=None):
	"""Run a status action: hold, release, reserve, book, sign_agreement, register, hand_over,
	block, unblock, cancel or reopen."""
	frappe.has_permission("Property Unit", "read", unit, throw=True)
	if action == "expire":
		frappe.throw("Holds expire automatically.", frappe.PermissionError)
	return unit_status.transition(unit, action, reason=reason, held_for=held_for, hours=hours)


@frappe.whitelist(methods=["POST"])
def hold(unit, held_for=None, reason=None, hours=None):
	return act(unit, "hold", reason=reason, held_for=held_for, hours=hours)


@frappe.whitelist(methods=["POST"])
def release(unit, reason=None):
	return act(unit, "release", reason=reason)


@frappe.whitelist()
def history(unit):
	frappe.has_permission("Property Unit", "read", unit, throw=True)
	return frappe.get_all(
		"Unit Status Log",
		filters={"unit": unit},
		fields=["action", "from_status", "to_status", "user", "logged_at", "reason"],
		order_by="logged_at desc, creation desc",
		limit=50,
	)
