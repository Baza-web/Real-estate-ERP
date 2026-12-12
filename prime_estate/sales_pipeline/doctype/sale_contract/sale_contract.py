import frappe
from frappe.model.document import Document

from prime_estate.services import sale_contract


class SaleContract(Document):
	def validate(self):
		if self.unit:
			self.project = frappe.db.get_value("Property Unit", self.unit, "project")
		if self.docstatus == 0:
			sale_contract.generate_schedule(self)

	def on_submit(self):
		sale_contract.on_submit(self)

	def before_cancel(self):
		sale_contract.before_cancel(self)

	def on_cancel(self):
		sale_contract.on_cancel(self)
