"""Price-from / stock roll-up: Property Unit → Project Product → Development Project.

Rule (BUILD_PROMPT 3A): price-from is never typed. It is the cheapest *Available* unit.
Only units with status "Available" count as sellable stock; "Blocked" units are excluded
from totals so management holds don't distort sold %.
"""

import frappe
from frappe.utils import flt

SELLABLE = "Available"
EXCLUDED_FROM_TOTAL = ("Blocked",)
SOLD_STATUSES = ("Booked", "Agreement Signed", "Registered", "Handed Over")


def on_unit_change(doc, method=None):
	old = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
	products = {doc.product}
	projects = {doc.project}
	if old:
		if old.product:
			products.add(old.product)
		if old.project:
			projects.add(old.project)
	_refresh(products, projects)


def on_unit_trash(doc, method=None):
	# The unit row still exists during on_trash; exclude it explicitly.
	_refresh({doc.product}, {doc.project}, exclude_unit=doc.name)


def on_product_trash(doc, method=None):
	refresh_project(doc.project)


def _refresh(products, projects, exclude_unit=None):
	for product in filter(None, products):
		refresh_product(product, exclude_unit=exclude_unit)
	for project in filter(None, projects):
		refresh_project(project, exclude_unit=exclude_unit)


def _unit_filters(field, value, exclude_unit=None):
	filters = {field: value, "status": ["not in", EXCLUDED_FROM_TOTAL]}
	if exclude_unit:
		filters["name"] = ["!=", exclude_unit]
	return filters


def summarize_units(field, value, exclude_unit=None):
	units = frappe.get_all(
		"Property Unit",
		filters=_unit_filters(field, value, exclude_unit),
		fields=["status", "list_price"],
	)
	available = [u for u in units if u.status == SELLABLE]
	prices = [flt(u.list_price) for u in available if flt(u.list_price) > 0]
	sold = [u for u in units if u.status in SOLD_STATUSES]
	return frappe._dict(
		total=len(units),
		available=len(available),
		sold=len(sold),
		price_from=min(prices) if prices else 0,
		price_to=max(prices) if prices else 0,
	)


def refresh_product(product, exclude_unit=None):
	if not frappe.db.exists("Project Product", product):
		return
	s = summarize_units("product", product, exclude_unit)
	frappe.db.set_value(
		"Project Product",
		product,
		{
			"price_from": s.price_from,
			"price_to": s.price_to,
			"units_total": s.total,
			"units_available": s.available,
			"availability_label": availability_label(s.available, s.total),
		},
		update_modified=False,
	)


def refresh_project(project, exclude_unit=None):
	if not frappe.db.exists("Development Project", project):
		return
	s = summarize_units("project", project, exclude_unit)
	frappe.db.set_value(
		"Development Project",
		project,
		{
			"price_from": s.price_from,
			"price_to": s.price_to,
			"total_units": s.total,
			"available_units": s.available,
			"sold_percent": round(100.0 * s.sold / s.total, 2) if s.total else 0,
		},
		update_modified=False,
	)


def availability_label(available, total):
	if not total:
		return "No units yet"
	if not available:
		return "Sold out"
	return f"{available} of {total} available"


def refresh_all():
	"""Recompute every product and project (used by demo setup and after imports)."""
	for name in frappe.get_all("Project Product", pluck="name"):
		refresh_product(name)
	for name in frappe.get_all("Development Project", pluck="name"):
		refresh_project(name)
