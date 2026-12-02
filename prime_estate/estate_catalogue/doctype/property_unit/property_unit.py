# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PropertyUnit(Document):
	"""Phase 0: minimal unit record so products and projects show live stock and price-from.

	Phase 1 adds the controlled status machine, atomic holds, the pricing engine and the
	accounting dimension. Until then status is edited by catalogue managers.
	"""

	def validate(self):
		product_project = frappe.db.get_value("Project Product", self.product, "project")
		if product_project != self.project:
			frappe.throw(
				_("Product {0} belongs to project {1}, not {2}.").format(
					self.product, product_project, self.project
				)
			)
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
