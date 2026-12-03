import frappe

from prime_estate.services import portal


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/my-units"
		raise frappe.Redirect

	context.no_cache = 1
	context.title = "My Units"
	context.units = portal.my_units(frappe.session.user)
