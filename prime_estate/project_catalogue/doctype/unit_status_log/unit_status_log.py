import frappe
from frappe.model.document import Document


class UnitStatusLog(Document):
	"""Insert-only audit trail written exclusively by
	services/unit_status.transition(). Never edited or deleted once written --
	a `force` cleanup in tests goes through frappe.db.delete() directly,
	bypassing this controller, rather than through these hooks.
	"""

	def on_update(self):
		if not self.flags.in_insert:
			frappe.throw(frappe._("Unit Status Log entries cannot be modified."))

	def on_trash(self):
		frappe.throw(frappe._("Unit Status Log entries cannot be deleted."))
