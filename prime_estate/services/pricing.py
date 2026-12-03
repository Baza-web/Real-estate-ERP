"""Phase 0's plain MIN/MAX aggregate over Property Unit.list_price (still
used by Development Project.price_from/price_to and Project Product.price_
from/price_to -- unchanged below), plus Phase 2a's actual pricing engine:
computing that list_price from a Unit Price List/Unit Price Rule instead of
it being hand-typed, and Unit Price Quote's discount-approval guard.

Rule: Unit Price List/Unit Price Quote state changes only ever go through
transition_list()/transition_quote() below -- never write workflow_state
directly -- same discipline as Property Unit.status / services.unit_status.
Neither function calls frappe.db.commit() itself, same as every other
service in this app.
"""

from collections import namedtuple

import frappe
from frappe.utils import cint, flt

ProductTotals = namedtuple("ProductTotals", ["total_units", "available_units", "price_from", "price_to"])
PriceRange = namedtuple("PriceRange", ["price_from", "price_to"])

#: Section 4.3: Draft -> Pending Approval -> Active -> Superseded.
LIST_TRANSITIONS: dict[str, set[str]] = {
	"Draft": {"Pending Approval"},
	"Pending Approval": {"Active", "Draft"},
	"Active": {"Superseded"},
	"Superseded": set(),
}

#: A discount can go straight Draft -> Approved if it's within threshold;
#: past it, it must detour through Pending Approval (and a Sales Manager).
QUOTE_TRANSITIONS: dict[str, set[str]] = {
	"Draft": {"Pending Approval", "Approved"},
	"Pending Approval": {"Approved", "Rejected"},
	"Approved": set(),
	"Rejected": {"Draft"},
}

#: A discount above this % of the quote's subtotal cannot reach Approved
#: except via Pending Approval, and then only by a Sales Manager. Section
#: 4.3's "discount above thresholds goes through a ... workflow" -- the
#: actual number is a business call, not a technical one; revisit once a
#: real pricing policy sets it.
DISCOUNT_APPROVAL_THRESHOLD_PERCENT = 5

#: view_tags is a free-text comma-separated field (Property Unit); these are
#: the only tags a Unit Price Rule can price a premium for.
VIEW_PREMIUM_FIELDS = {
	"sea": "premium_sea",
	"lake": "premium_lake",
	"park": "premium_park",
	"road": "premium_road",
	"city": "premium_city",
}

#: Property Unit.status values that count as "sold" for phase escalation --
#: everything past the active hold/reservation pipeline. Blocked/Cancelled
#: units are neither sold nor available, so excluded from both sides.
SOLD_STATUSES = {"Reserved", "Booked", "Agreement Signed", "Registered", "Handed Over"}


def product_unit_totals(project_product: str) -> ProductTotals:
	row = frappe.db.sql(
		"""
		select
			count(*) as total_units,
			sum(case when status = 'Available' then 1 else 0 end) as available_units,
			min(case when status = 'Available' then list_price end) as price_from,
			max(case when status = 'Available' then list_price end) as price_to
		from `tabProperty Unit`
		where project_product = %s and active = 1
		""",
		project_product,
		as_dict=True,
	)[0]
	return ProductTotals(
		total_units=row.total_units or 0,
		available_units=row.available_units or 0,
		price_from=flt(row.price_from),
		price_to=flt(row.price_to),
	)


def project_unit_totals(project: str) -> PriceRange:
	row = frappe.db.sql(
		"""
		select
			min(case when status = 'Available' then list_price end) as price_from,
			max(case when status = 'Available' then list_price end) as price_to
		from `tabProperty Unit`
		where project = %s and active = 1
		""",
		project,
		as_dict=True,
	)[0]
	return PriceRange(price_from=flt(row.price_from), price_to=flt(row.price_to))


def get_active_price_list(project: str) -> str | None:
	return frappe.db.get_value("Unit Price List", {"project": project, "workflow_state": "Active"}, "name")


def percent_sold(project_product: str) -> float:
	row = frappe.db.sql(
		"""
		select
			count(*) as total,
			sum(case when status in %(sold)s then 1 else 0 end) as sold
		from `tabProperty Unit`
		where project_product = %(project_product)s and active = 1
		""",
		{"sold": tuple(SOLD_STATUSES), "project_product": project_product},
		as_dict=True,
	)[0]
	if not row.total:
		return 0.0
	return flt(row.sold) / row.total * 100


def compute_price(unit, price_list_name: str | None = None) -> dict | None:
	"""The Section 4.3 formula, component by component. `unit` is a Property
	Unit name or an already-loaded (possibly unsaved) Document -- the latter
	so Property Unit.validate() can price itself mid-save without a
	not-yet-committed doc disappearing on a re-fetch.

	Returns None (never raises) when the project has no price_list_name and
	none was passed -- the caller's job to decide what "no price" means
	(Property Unit falls back to whatever list_price already holds; the
	bulk re-price/quote callers require one and throw themselves).
	"""
	if isinstance(unit, str):
		unit = frappe.get_doc("Property Unit", unit)

	price_list_name = price_list_name or get_active_price_list(unit.project)
	if not price_list_name:
		return None

	price_list = frappe.get_cached_doc("Unit Price List", price_list_name)
	rule = next((r for r in price_list.rules if r.project_product == unit.project_product), None)
	if not rule:
		frappe.throw(
			frappe._("Price List {0} has no Unit Price Rule for Project Product {1}.").format(
				price_list_name, unit.project_product
			)
		)

	area = flt(unit.plot_extent_perches) if rule.rate_basis == "Per Perch" else (flt(unit.area_super) or flt(unit.area_carpet))
	base_amount = flt(rule.base_rate) * area

	floors_above_start = max(0, cint(unit.floor_no) - cint(rule.start_floor))
	floor_rise_amount = flt(rule.floor_rise_amount) * floors_above_start

	tags = {t.strip().lower() for t in (unit.view_tags or "").split(",") if t.strip()}
	view_premium_amount = sum(
		flt(rule.get(field)) for tag, field in VIEW_PREMIUM_FIELDS.items() if tag in tags
	)

	corner_premium_amount = flt(rule.corner_premium) if unit.is_corner else 0.0
	parking_premium_amount = flt(rule.parking_slot_rate) * cint(unit.parking_slots)

	pre_escalation_subtotal = (
		base_amount + floor_rise_amount + view_premium_amount + corner_premium_amount + parking_premium_amount
	)

	escalation_amount = 0.0
	if rule.phase_escalation_percent and percent_sold(unit.project_product) >= flt(
		rule.phase_escalation_after_percent_sold
	):
		escalation_amount = pre_escalation_subtotal * flt(rule.phase_escalation_percent) / 100

	return {
		"base_amount": base_amount,
		"floor_rise_amount": floor_rise_amount,
		"view_premium_amount": view_premium_amount,
		"corner_premium_amount": corner_premium_amount,
		"parking_premium_amount": parking_premium_amount,
		"escalation_amount": escalation_amount,
		"subtotal": pre_escalation_subtotal + escalation_amount,
	}


@frappe.whitelist()
def bulk_reprice(project: str, apply: bool = False) -> list[dict]:
	"""Preview (apply=False, the default) or write (apply=True) every active
	unit's computed list_price against the project's Active Unit Price List.
	Always returns the before/after rows -- the desk button shows the
	preview table from the same call it then confirms to actually apply.
	"""
	if not get_active_price_list(project):
		frappe.throw(frappe._("Project {0} has no Active Unit Price List.").format(project))

	units = frappe.get_all(
		"Property Unit", filters={"project": project, "active": 1}, fields=["name", "list_price"]
	)
	rows = []
	for u in units:
		totals = compute_price(u.name)
		if not totals:
			continue
		rows.append({"unit": u.name, "old_price": flt(u.list_price), "new_price": totals["subtotal"]})
		if apply:
			frappe.db.set_value("Property Unit", u.name, "list_price", totals["subtotal"], update_modified=False)
	return rows


@frappe.whitelist()
def transition_list(price_list: str, new_state: str) -> None:
	doc = frappe.get_doc("Unit Price List", price_list)
	if new_state not in LIST_TRANSITIONS.get(doc.workflow_state, set()):
		frappe.throw(
			frappe._("Cannot move price list {0} from {1} to {2}.").format(
				price_list, doc.workflow_state, new_state
			)
		)

	if new_state == "Active":
		other_active = frappe.get_all(
			"Unit Price List",
			filters={"project": doc.project, "workflow_state": "Active", "name": ["!=", doc.name]},
			pluck="name",
		)
		for name in other_active:
			frappe.db.set_value("Unit Price List", name, "workflow_state", "Superseded")

	doc.workflow_state = new_state
	doc.save(ignore_permissions=True)

	if new_state == "Active":
		bulk_reprice(doc.project, apply=True)


@frappe.whitelist()
def transition_quote(quote: str, new_state: str) -> None:
	doc = frappe.get_doc("Unit Price Quote", quote)
	if new_state not in QUOTE_TRANSITIONS.get(doc.workflow_state, set()):
		frappe.throw(
			frappe._("Cannot move quote {0} from {1} to {2}.").format(quote, doc.workflow_state, new_state)
		)

	if new_state == "Approved":
		discount_percent = (flt(doc.discount_amount) / flt(doc.subtotal) * 100) if doc.subtotal else 0
		if discount_percent > DISCOUNT_APPROVAL_THRESHOLD_PERCENT:
			if doc.workflow_state != "Pending Approval":
				frappe.throw(
					frappe._(
						"A discount of {0:.1f}% exceeds the {1}% approval threshold -- route this quote"
						" through Pending Approval first."
					).format(discount_percent, DISCOUNT_APPROVAL_THRESHOLD_PERCENT)
				)
			if "Sales Manager" not in frappe.get_roles() and "System Manager" not in frappe.get_roles():
				frappe.throw(frappe._("Only a Sales Manager can approve a discount above the threshold."))

	doc.workflow_state = new_state
	doc.save(ignore_permissions=True)
