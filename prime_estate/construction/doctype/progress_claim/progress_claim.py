import frappe
from frappe.model.document import Document
from frappe.utils import flt

from prime_estate.services import construction


class ProgressClaim(Document):
	def validate(self):
		if frappe.db.get_value("Cost Code", self.cost_code, "building") != self.building:
			frappe.throw(
				frappe._("Cost Code {0} does not belong to Building {1}.").format(self.cost_code, self.building)
			)
		if not frappe.db.get_value("Account", self.construction_expense_account, "is_construction_cost"):
			frappe.throw(
				frappe._("Construction Expense Account {0} is not flagged Is Construction Cost.").format(
					self.construction_expense_account
				)
			)

		self.retention_held = flt(self.certified_value) * flt(self.retention_percent) / 100
		self.net_payable = flt(self.certified_value) - flt(self.retention_held) - flt(self.advance_recovery)

	def on_submit(self):
		construction.post_progress_claim(self)

	def on_cancel(self):
		construction.unpost_progress_claim(self)
