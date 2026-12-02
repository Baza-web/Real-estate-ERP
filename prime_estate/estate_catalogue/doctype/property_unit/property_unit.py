# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

INITIAL_STATUSES = ("Available",)


class PropertyUnit(Document):
	"""A plot, house or apartment. Status changes only through the status machine
	(`prime_estate.services.unit_status.transition`), which logs every move."""

	def validate(self):
		product_project = frappe.db.get_value("Project Product", self.product, "project")
		if product_project != self.project:
			frappe.throw(
				_("Product {0} belongs to project {1}, not {2}.").format(
					self.product, product_project, self.project
				)
			)
		self.validate_structure()
		if flt(self.list_price) < 0:
			frappe.throw(_("List price can't be negative."))
		if self.status == "Available" and not flt(self.list_price):
			frappe.msgprint(
				_(
					"Unit {0} is Available but has no list price, so it won't count towards price-from."
				).format(self.unit_code),
				indicator="orange",
				alert=True,
			)
		if not self.currency:
			self.currency = frappe.db.get_value("Project Product", self.product, "currency") or "LKR"

	def before_save(self):
		self.guard_status()

	def guard_status(self):
		if self.flags.via_status_machine:
			return
		if self.is_new():
			if self.status not in INITIAL_STATUSES:
				frappe.throw(
					_("New units start as Available. Use the status actions to change it afterwards.")
				)
			return
		before = self.get_doc_before_save()
		if before and before.status != self.status:
			frappe.throw(
				_("Unit status can't be edited directly. Use the status actions (Hold, Reserve, Book…)."),
				frappe.PermissionError,
			)

	def validate_structure(self):
		if self.floor_ref and not self.building:
			self.building = frappe.db.get_value("Floor", self.floor_ref, "building")
		if self.building:
			b = frappe.db.get_value("Building", self.building, ["project", "building_name"], as_dict=True)
			if not b or b.project != self.project:
				frappe.throw(
					_("Building {0} is not part of project {1}.").format(self.building, self.project)
				)
			self.building_name = b.building_name
		else:
			self.building_name = None
		if self.floor_ref:
			f = frappe.db.get_value("Floor", self.floor_ref, ["building", "floor_number"], as_dict=True)
			if not f or f.building != self.building:
				frappe.throw(_("Floor {0} is not in building {1}.").format(self.floor_ref, self.building))
			self.floor = f.floor_number
		else:
			self.floor = None

	def on_trash(self):
		if frappe.flags.unit_purge:
			return
		if frappe.db.exists("Unit Status Log", {"unit": self.name}) or frappe.db.exists(
			"Unit Hold", {"unit": self.name}
		):
			frappe.throw(
				_("Unit {0} has a status history and can't be deleted. Block it instead.").format(self.name)
			)
