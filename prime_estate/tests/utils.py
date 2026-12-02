"""Shared fixtures for Phase 0 tests."""

import io
import random

import frappe
from PIL import Image, ImageDraw

TEST_PROJECT = "_Test Lotus Project"


def make_project(name=TEST_PROJECT, **kw):
	if frappe.db.exists("Development Project", name):
		return frappe.get_doc("Development Project", name)
	return frappe.get_doc(
		{
			"doctype": "Development Project",
			"project_name": name,
			"project_type": "Apartment",
			"currency": "LKR",
			"published": 1,
			**kw,
		}
	).insert()


def make_product(project, code, name=None, category="Apartment", **kw):
	docname = f"{project}-{code}"
	if frappe.db.exists("Project Product", docname):
		return frappe.get_doc("Project Product", docname)
	return frappe.get_doc(
		{
			"doctype": "Project Product",
			"project": project,
			"product_name": name or code,
			"product_code": code,
			"category": category,
			"currency": "LKR",
			**kw,
		}
	).insert()


def make_unit(code, project, product, price, status="Available", building=None, floor=None, **kw):
	"""Create a unit (always Available first), then walk it to `status` through the status machine."""
	from prime_estate.services.structure import place
	from prime_estate.services.unit_status import advance_to

	doc = frappe.get_doc(
		{
			"doctype": "Property Unit",
			"unit_code": code,
			"project": project,
			"product": product,
			"list_price": price,
			**place(project, building, floor),
			**kw,
		}
	).insert()
	if status != "Available":
		advance_to(doc.name, status, reason="test setup")
		doc.reload()
	return doc


def purge_units(project):
	from prime_estate.services.unit_status import purge_unit

	for name in frappe.get_all("Property Unit", filters={"project": project}, pluck="name"):
		purge_unit(name)


def image_bytes(seed=1, size=(1600, 1200), shrink=False):
	rnd = random.Random(seed)
	img = Image.new("RGB", size, (rnd.randint(0, 80), rnd.randint(0, 80), rnd.randint(60, 140)))
	d = ImageDraw.Draw(img)
	for _ in range(25):
		x, y = rnd.randint(0, size[0] - 100), rnd.randint(0, size[1] - 100)
		d.rectangle(
			[x, y, x + rnd.randint(30, 300), y + rnd.randint(30, 300)],
			fill=(rnd.randint(100, 255), rnd.randint(100, 255), rnd.randint(100, 255)),
		)
	if shrink:
		img = img.resize((size[0] // 2, size[1] // 2))
	buf = io.BytesIO()
	img.save(buf, "JPEG", quality=90)
	return buf.getvalue()


def make_file(content, name="test.jpg", private=0):
	f = frappe.get_doc({"doctype": "File", "file_name": name, "content": content, "is_private": private})
	f.insert(ignore_permissions=True)
	return f.file_url


def make_gallery_item(project, status="Approved", seed=1, size=(1600, 1200), shrink=False, **kw):
	item = frappe.get_doc(
		{
			"doctype": "Gallery Item",
			"project": project,
			"media_type": kw.pop("media_type", "Photo"),
			"source": kw.pop("source", "Own Photographer"),
			"file": make_file(image_bytes(seed, size, shrink), name=f"t{seed}.jpg"),
			"use_internal": 1,
			**kw,
		}
	).insert()
	if status != "Uploaded":
		item.reload()
		item.status = status
		item.save()
	item.reload()
	return item


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}
		)
		user.insert(ignore_permissions=True)
		user.add_roles(*roles)
	return email
