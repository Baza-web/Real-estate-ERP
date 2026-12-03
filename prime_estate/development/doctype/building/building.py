import frappe
from frappe.model.document import Document


class Building(Document):
	def on_trash(self):
		if frappe.db.exists("Floor", {"building": self.name}):
			frappe.throw(frappe._("Cannot delete a Building that still has Floor records."))
