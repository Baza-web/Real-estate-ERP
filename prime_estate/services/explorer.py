"""3D explorer payloads (public).

Clients see a live model of a project built from its Property Units. Only public information
leaves the server:
- internal statuses are folded into Available / Reserved / Sold / Not released
- a price is sent only for Available units
- media comes from the Website media picker (approved, licensed, consented, not expired)
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from prime_estate.services.floorplan import get_plan
from prime_estate.services.picker import get_pickable_media

PUBLIC_STATUS = {
	"Available": "available",
	"Held": "reserved",
	"Reserved": "reserved",
	"Booked": "sold",
	"Agreement Signed": "sold",
	"Registered": "sold",
	"Handed Over": "sold",
	"Blocked": "unreleased",
	"Cancelled": "unreleased",
}
INTERIOR_ROOMS = {"Living", "Dining", "Kitchen", "Bedroom", "Bathroom", "Balcony", "Lobby"}
ROOM_ORDER = {"Living": 0, "Bedroom": 1, "Kitchen": 2, "Dining": 3, "Bathroom": 4, "Balcony": 5, "Lobby": 6}
MAX_IDEAS = 8


def get_project(project):
	doc = frappe.db.get_value(
		"Development Project",
		project,
		[
			"name",
			"project_name",
			"project_type",
			"route",
			"currency",
			"published",
			"explorer_enabled",
			"sales_whatsapp",
			"city",
			"district",
			"brand",
		],
		as_dict=True,
	)
	if not doc:
		frappe.throw(_("Project not found"), frappe.DoesNotExistError)
	visible = cint(doc.published) and cint(doc.explorer_enabled)
	if not visible and not frappe.has_permission("Development Project", "read", project):
		frappe.throw(_("Project not found"), frappe.DoesNotExistError)
	return doc


def _units(project):
	rows = frappe.get_all(
		"Property Unit",
		filters={"project": project},
		fields=[
			"name",
			"product",
			"building_name",
			"floor",
			"status",
			"list_price",
			"super_area",
			"carpet_area",
			"plot_extent",
			"facing",
			"view_tags",
			"is_corner",
		],
	)
	rows.sort(key=lambda u: (u.building_name or "", cint(u.floor), _natural(u.name)))
	return rows


def _natural(text):
	return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text or "")]


def public_unit(u):
	"""The only shape of a unit that leaves the server for clients (also used for realtime events)."""
	status = PUBLIC_STATUS.get(u.status, "sold")
	return {
		"code": u.name,
		"product": u.product,
		"building": u.get("building_name") or None,
		"floor": cint(u.floor) or None,
		"status": status,
		"price": flt(u.list_price) if status == "available" and flt(u.list_price) > 0 else None,
		"super_area": flt(u.super_area) or None,
		"carpet_area": flt(u.carpet_area) or None,
		"plot_extent": flt(u.plot_extent) or None,
		"facing": u.facing or None,
		"views": [v.strip() for v in (u.view_tags or "").split(",") if v.strip()],
		"corner": bool(cint(u.is_corner)),
	}


def _counts(units):
	counts = {"available": 0, "reserved": 0, "sold": 0, "unreleased": 0}
	for u in units:
		counts[u["status"]] += 1
	counts["total"] = len(units)
	return counts


def _rendition(item, label):
	for r in item.get("renditions") or []:
		if r.rendition == label:
			return r.file_url
	return item.get("file")


def _idea(item):
	return {
		"title": item.title,
		"room": item.room_type,
		"thumb": _rendition(item, "Thumbnail"),
		"full": _rendition(item, "Web"),
		"ai": bool(cint(item.artists_impression)),
	}


def _ideas_by_product(project, products):
	media = [
		m
		for m in get_pickable_media(project, "Website", limit=200)
		if m.media_type not in ("Document", "Video", "360") and m.file
	]
	shared_interiors = [m for m in media if not m.product and m.room_type in INTERIOR_ROOMS]
	shared_any = [m for m in media if not m.product and m.media_type != "Floor Plan"]
	out = {}
	for p in products:
		own = [m for m in media if m.product == p.name]
		own.sort(key=lambda m: (m.media_type == "Floor Plan", ROOM_ORDER.get(m.room_type, 50)))
		is_home = p.category in ("Apartment", "House", "Villa")
		picked = own + (shared_interiors if is_home else [])
		if not picked:
			picked = shared_any
		seen, ideas = set(), []
		for m in picked:
			if m.name in seen:
				continue
			seen.add(m.name)
			ideas.append(_idea(m))
			if len(ideas) >= MAX_IDEAS:
				break
		out[p.name] = {
			"items": ideas,
			"label": "Interior ideas"
			if is_home and any(i["room"] in INTERIOR_ROOMS for i in ideas)
			else "Gallery",
		}
	return out


def get_explorer_data(project):
	doc = get_project(project)
	products = frappe.get_all(
		"Project Product",
		filters={"project": doc.name},
		fields=[
			"name",
			"product_name",
			"product_code",
			"category",
			"bedrooms",
			"bathrooms",
			"parking_slots",
			"price_from",
			"units_available",
			"units_total",
			"sort_order",
			"super_area_min",
			"carpet_area_min",
			"floor_plan_model",
		],
		order_by="sort_order asc, price_from asc",
	)
	ideas = _ideas_by_product(doc.name, products)
	units = [public_unit(u) for u in _units(doc.name)]
	settings = frappe.get_cached_doc("Catalogue Settings")
	return {
		"project": {
			"name": doc.name,
			"title": doc.project_name,
			"type": doc.project_type,
			"route": doc.route if cint(doc.published) else None,
			"currency": doc.currency or "LKR",
			"city": doc.city or doc.district,
			"whatsapp": re.sub(r"\D", "", doc.sales_whatsapp or "") or None,
			"disclaimer": settings.artists_impression_disclaimer,
		},
		"products": [
			{
				"name": p.name,
				"title": p.product_name,
				"category": p.category,
				"bedrooms": cint(p.bedrooms) or None,
				"bathrooms": cint(p.bathrooms) or None,
				"parking": cint(p.parking_slots) or None,
				"ideas": ideas[p.name]["items"],
				"ideas_label": ideas[p.name]["label"],
				"plan": get_plan(p),
			}
			for p in products
		],
		"units": units,
		"counts": _counts(units),
		"as_of": str(now_datetime()),
	}


def get_explorer_status(project):
	doc = get_project(project)
	units = [public_unit(u) for u in _units(doc.name)]
	return {
		"units": {u["code"]: [u["status"], u["price"]] for u in units},
		"counts": _counts(units),
		"as_of": str(now_datetime()),
	}


def get_explorer_version(project):
	"""Cheap change stamp: clients poll this every few seconds and reload statuses only when it moves."""
	doc = get_project(project)
	logs = frappe.db.count("Unit Status Log", {"project": doc.name})
	rows = frappe.get_all(
		"Property Unit", filters={"project": doc.name}, fields=[{"MAX": "modified", "as": "latest"}]
	)
	latest = rows[0].latest if rows else None
	return f"{logs}:{latest or ''}"
