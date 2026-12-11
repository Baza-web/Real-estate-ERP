import frappe
from frappe.model.document import Document

from prime_estate.services import revenue_run


class RevenueRun(Document):
	def validate(self):
		if self.docstatus == 0:
			revenue_run.compute(self)

	def on_submit(self):
		revenue_run.post(self)

	def on_cancel(self):
		revenue_run.unpost(self)
