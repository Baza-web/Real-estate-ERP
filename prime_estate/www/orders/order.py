import frappe
from frappe.utils import formatdate

from prime_estate.services import portal


def get_context(context):
	name = frappe.form_dict.get("name")

	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = f"/login?redirect-to=/orders/{name}"
		raise frappe.Redirect

	order = portal.order_detail(frappe.session.user, name)
	if not order:
		frappe.throw(frappe._("This isn't one of your orders."), frappe.PermissionError)

	for row in order["payment"]["schedule"]:
		row["due_date"] = formatdate(row["due_date"]) if row["due_date"] else "-"

	context.no_cache = 1
	context.title = f"Payment Schedule | {order['unit_code']}"
	context.order = order
