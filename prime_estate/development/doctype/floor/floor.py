import frappe
from frappe.model.document import Document


class Floor(Document):
	def validate(self):
		existing = frappe.db.exists(
			"Floor", {"building": self.building, "floor_no": self.floor_no, "name": ["!=", self.name]}
		)
		if existing:
			frappe.throw(frappe._("Floor {0} already exists for this Building.").format(self.floor_no))

	def on_trash(self):
		if frappe.db.exists("Property Unit", {"floor": self.name}):
			frappe.throw(frappe._("Cannot delete a Floor that still has Property Units on it."))
