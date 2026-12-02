# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import today


class GalleryUsage(Document):
	def validate(self):
		if not self.used_on:
			self.used_on = today()

	def after_insert(self):
		self.update_item_counters()

	def on_trash(self):
		self.update_item_counters(exclude_self=True)

	def update_item_counters(self, exclude_self=False):
		filters = {"gallery_item": self.gallery_item}
		if exclude_self:
			filters["name"] = ["!=", self.name]
		rows = frappe.get_all("Gallery Usage", filters=filters, fields=["used_on"], order_by="used_on desc")
		frappe.db.set_value(
			"Gallery Item",
			self.gallery_item,
			{"usage_count": len(rows), "last_used_on": rows[0].used_on if rows else None},
			update_modified=False,
		)
