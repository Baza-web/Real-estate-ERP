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
from frappe.utils import flt, getdate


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
			_("Property Unit {0} is already on Sales Order {1}.").format(doc.property_unit, clashing[0])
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


def _grant_portal_access(customer_name: str, email: str, contact_name: str) -> dict:
	email = email.strip().lower()
	customer = frappe.get_doc("Customer", customer_name)

	if not frappe.db.exists("Contact", {"email_id": email}):
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": contact_name or customer.customer_name,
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
				"first_name": contact_name or customer.customer_name,
				"user_type": "Website User",
				"send_welcome_email": 1,
			}
		).insert(ignore_permissions=True)

	already_granted = any(row.user == email for row in customer.portal_users)
	if not already_granted:
		customer.append("portal_users", {"user": email})
		customer.save(ignore_permissions=True)

	return {"customer": customer.name, "user": email, "already_granted": already_granted}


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

	return _grant_portal_access(so.customer, so.contact_email, so.contact_person or so.customer_name)


@frappe.whitelist()
def grant_portal_access_for_sale_contract(sale_contract: str) -> dict:
	"""Same as grant_portal_access() above, but for a Sale Contract -- which
	has no contact_email field of its own, so this reads the Customer's own
	primary-contact email instead (Customer.email_id, fetched from
	Customer Primary Contact)."""
	sc = frappe.get_doc("Sale Contract", sale_contract)
	customer = frappe.get_doc("Customer", sc.customer)
	if not customer.email_id:
		frappe.throw(
			_(
				"Customer {0} has no primary contact email to grant portal access to --"
				" set a Customer Primary Contact first."
			).format(customer.name)
		)

	return _grant_portal_access(customer.name, customer.email_id, customer.customer_name)


def _unit_hero_photo(property_unit: str) -> str | None:
	"""Phase 9c: a buyer's own unit card/order page gets its hero photo too,
	same curated-lookup discipline as get_unit_media() (Phase 4d) but a
	direct query rather than that function's desk-only whitelisted
	endpoint -- a Website User buyer has no desk "read" permission on
	Property Unit for frappe.has_permission() to grant there."""
	return frappe.db.get_value(
		"Gallery Item",
		{
			"property_unit": property_unit,
			"media_type": ["!=", "Video"],
			"status": "Approved for Use",
			"image": ["is", "set"],
		},
		"image",
		order_by="is_hero desc, sort_order asc",
	)


def _support_contact(company: str) -> dict:
	"""Phase 9c: a buyer confused about an overdue instalment gets a real
	in-app path to reach someone, sourced from Company.phone_no/email (both
	already-standard ERPNext fields -- no new schema) rather than a
	hardcoded or invented number. Either key is None, never a placeholder,
	when the company hasn't filled that field in."""
	phone, email = frappe.db.get_value("Company", company, ["phone_no", "email"]) or (None, None)
	return {"phone": phone or None, "email": email or None}


def _unit_payload(reference_doctype: str, reference_name: str, unit, schedule_rows: list[dict]) -> dict:
	project = frappe.get_cached_doc("Development Project", unit.project)
	today = getdate()

	# Computed from payment_amount/paid_amount, not each row's own
	# `outstanding` field: ERPNext only keeps `outstanding` in sync with
	# `paid_amount` across a real Payment Entry reconciliation -- at submit
	# time it's reset assuming nothing's been settled yet.
	schedule = []
	for row in schedule_rows:
		outstanding = flt(row.payment_amount) - flt(row.paid_amount)
		schedule.append(
			{
				"description": row.description,
				"due_date": row.due_date,
				"amount": flt(row.payment_amount),
				"paid": flt(row.paid_amount),
				"outstanding": outstanding,
				"overdue": bool(row.due_date and getdate(row.due_date) < today and outstanding > 0),
			}
		)
	total = sum(row["amount"] for row in schedule)
	paid = sum(row["paid"] for row in schedule)

	return {
		"reference_doctype": reference_doctype,
		"reference_name": reference_name,
		"unit_code": unit.unit_code,
		"project_name": project.project_name,
		"project_slug": project.name,
		"status": unit.status,
		"photo": _unit_hero_photo(unit.name),
		"support": _support_contact(project.company),
		"payment": {
			"total": total,
			"paid": paid,
			"outstanding": total - paid,
			"schedule": schedule,
		},
	}


def _sales_order_units(customers: list[str]) -> list[dict]:
	orders = frappe.get_all(
		"Sales Order",
		filters={
			"customer": ["in", customers],
			"docstatus": ["!=", 2],
			"property_unit": ["is", "set"],
		},
		fields=["name", "property_unit"],
	)

	units = []
	for order in orders:
		unit = frappe.get_doc("Property Unit", order.property_unit)
		rows = frappe.get_all(
			"Payment Schedule",
			filters={"parent": order.name, "parenttype": "Sales Order"},
			fields=["description", "due_date", "payment_amount", "paid_amount"],
			order_by="idx",
		)
		units.append(_unit_payload("Sales Order", order.name, unit, rows))
	return units


def _sale_contract_units(customers: list[str]) -> list[dict]:
	# Only submitted (signed) contracts -- a buyer shouldn't see a still-
	# negotiable draft's tentative price/schedule.
	contracts = frappe.get_all(
		"Sale Contract",
		filters={"customer": ["in", customers], "docstatus": 1},
		fields=["name", "unit"],
	)

	units = []
	for contract in contracts:
		unit = frappe.get_doc("Property Unit", contract.unit)
		rows = frappe.get_all(
			"Sale Contract Payment Schedule",
			filters={"parent": contract.name, "parenttype": "Sale Contract"},
			fields=["description", "due_date", "payment_amount", "paid_amount"],
			order_by="idx",
		)
		units.append(_unit_payload("Sale Contract", contract.name, unit, rows))
	return units


def my_units(user: str | None = None) -> list[dict]:
	"""The curated payload for /my-units: only this buyer's own units (be it
	via a Sales Order or a signed Sale Contract), with their live status and
	a per-instalment payment schedule. Mirrors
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

	return _sales_order_units(customers) + _sale_contract_units(customers)


def order_detail(user: str, reference_name: str) -> dict | None:
	"""Looks up exactly one of this buyer's own units by name -- same
	authorization and payload shape as my_units(), for /orders/<name>. Never
	returns another buyer's order, even if the name is guessed."""
	user = user or frappe.session.user
	if user == "Guest" or not reference_name:
		return None

	customers = frappe.get_all(
		"Portal User", filters={"parenttype": "Customer", "user": user}, pluck="parent"
	)
	if not customers:
		return None

	for unit in _sales_order_units(customers) + _sale_contract_units(customers):
		if unit["reference_name"] == reference_name:
			return unit
	return None
