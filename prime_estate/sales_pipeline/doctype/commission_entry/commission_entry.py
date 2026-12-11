import frappe
from frappe import _
from frappe.model.document import Document


class CommissionEntry(Document):
	def validate(self):
		if self.is_new():
			return
		previous_status = frappe.db.get_value("Commission Entry", self.name, "status")
		if previous_status and previous_status != self.status:
			frappe.throw(
				_(
					"Commission Entry status can only change via the Approve / Mark Paid / Void actions"
					" -- use those instead of editing the Status field directly."
				)
			)
