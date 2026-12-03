import frappe
from frappe.model.document import Document

#: Only ever changed via services.pricing.transition_list() -- this field
#: stays read_only in the doctype and is never edited directly outside it,
#: same discipline as Property Unit.status / services.unit_status.
STATES = ["Draft", "Pending Approval", "Active", "Superseded"]


class UnitPriceList(Document):
	def validate(self):
		if self.workflow_state not in STATES:
			frappe.throw(frappe._("Invalid price list state: {0}").format(self.workflow_state))
		if not self.rules:
			frappe.throw(frappe._("Add at least one Unit Price Rule."))
