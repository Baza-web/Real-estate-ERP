"""Buyer portal (docs/BUYER_PORTAL_PLAN.md): a logged-in buyer's read-only
view of their own units, status, and payment plan.

Two different "narrow window" disciplines meet here, and they're not the
same one:

- my_units() follows the same curated-payload rule as
  services.explorer.public_unit() -- a buyer must never see another
  buyer's data, internal notes, or hold/cost-basis fields, even though
  they're authenticated (not a guest).
- grant_portal_access() leans on ERPNext's own Customer.validate()/
  on_update() (add_role_for_user()/link_portal_users_to_contacts() in
  erpnext.controllers.website_list_for_contact) to do the role grant and
  Contact linking -- we only need to get a Portal User row onto the
  Customer and save it.
"""

import frappe
from frappe import _
from frappe.utils import flt


def validate_sales_order(doc, method=None):
	"""doc_events hook: a Property Unit can be on at most one non-cancelled
	Sales Order at a time. Doesn't touch Property Unit.status -- that stays
	governed exclusively by services.unit_status.transition().
	"""
	if not doc.property_unit:
		return

	clashing = frappe.get_all(
		"Sales Order",
		filters={
			"property_unit": doc.property_unit,
			"name": ["!=", doc.name or ""],
			"docstatus": ["!=", 2],
		},
		limit=1,
		pluck="name",
	)
	if clashing:
		frappe.throw(
			_("Property Unit {0} is already on Sales Order {1}.").format(
				doc.property_unit, clashing[0]
			)
		)


def _get_or_create_item_for_product(project_product: str) -> str:
	"""Get-or-create the sellable, non-stock Item billed for a Project
	Product's units. Idempotent: safe to call every time a Sales Order
	needs a line for this product.
	"""
	product = frappe.get_doc("Project Product", project_product)
	if product.item and frappe.db.exists("Item", product.item):
		return product.item

	item_code = product.product_code
	if not frappe.db.exists("Item", item_code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": item_code,
				"item_name": product.product_name,
				"item_group": "Products",
				"stock_uom": "Nos",
				"is_stock_item": 0,
				"include_item_in_manufacturing": 0,
			}
		).insert(ignore_permissions=True)

	product.db_set("item", item_code, update_modified=False)
	return item_code


@frappe.whitelist()
def grant_portal_access(sales_order: str) -> dict:
	"""Staff-only action (see the "Grant Portal Access" button on the Sales
	Order form): give the order's buyer a portal login tied to their
	Customer, so they can see my_units() below. Idempotent -- calling this
	again for the same order/customer is a no-op past the first call.
	"""
	so = frappe.get_doc("Sales Order", sales_order)
	if not so.contact_email:
		frappe.throw(_("Sales Order {0} has no contact email to grant portal access to.").format(so.name))

	email = so.contact_email.strip().lower()
	customer = frappe.get_doc("Customer", so.customer)

	if not frappe.db.exists("Contact", {"email_id": email}):
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": so.contact_person or so.customer_name,
				"email_ids": [{"email_id": email, "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": customer.name}],
			}
		)
		contact.insert(ignore_permissions=True)

	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": so.contact_person or so.customer_name,
				"user_type": "Website User",
				"send_welcome_email": 1,
			}
		).insert(ignore_permissions=True)

	already_granted = any(row.user == email for row in customer.portal_users)
	if not already_granted:
		customer.append("portal_users", {"user": email})
		customer.save(ignore_permissions=True)

	return {"customer": customer.name, "user": email, "already_granted": already_granted}


def my_units(user: str | None = None) -> list[dict]:
	"""The curated payload for /my-units: only this buyer's own units, with
	their live status and payment summary. Mirrors
	services.explorer.public_unit()'s discipline -- no internal notes, no
	hold fields, no other buyer's data.
	"""
	user = user or frappe.session.user
	if user == "Guest":
		return []

	customers = frappe.get_all(
		"Portal User", filters={"parenttype": "Customer", "user": user}, pluck="parent"
	)
	if not customers:
		return []

	orders = frappe.get_all(
		"Sales Order",
		filters={
			"customer": ["in", customers],
			"docstatus": ["!=", 2],
			"property_unit": ["is", "set"],
		},
		fields=["name", "property_unit", "transaction_date", "grand_total"],
	)

	units = []
	for order in orders:
		unit = frappe.get_doc("Property Unit", order.property_unit)
		project = frappe.get_cached_doc("Development Project", unit.project)
		schedule = frappe.get_all(
			"Payment Schedule",
			filters={"parent": order.name, "parenttype": "Sales Order"},
			fields=["payment_amount", "paid_amount"],
			order_by="idx",
		)
		# Computed from payment_amount/paid_amount, not the schedule row's own
		# `outstanding` field: ERPNext only keeps `outstanding` in sync with
		# `paid_amount` across a real Payment Entry reconciliation -- at
		# submit time it's reset assuming nothing's been settled yet.
		total = sum(flt(row.payment_amount) for row in schedule)
		paid = sum(flt(row.paid_amount) for row in schedule)
		outstanding = total - paid

		units.append(
			{
				"sales_order": order.name,
				"unit_code": unit.unit_code,
				"project_name": project.project_name,
				"project_slug": project.name,
				"status": unit.status,
				"payment": {
					"total": total,
					"paid": paid,
					"outstanding": outstanding,
				},
			}
		)

	return units
