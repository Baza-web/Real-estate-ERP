import frappe
from frappe.model.document import Document

from prime_estate.services import cancellation


class ContractCancellation(Document):
	def validate(self):
		cancellation.compute(self)

	def on_submit(self):
		cancellation.process(self)

	def on_cancel(self):
		frappe.throw(
			frappe._(
				"A processed Contract Cancellation cannot itself be cancelled -- it would mean"
				" un-forfeiting, reversing the refund, and restoring the original Sale Contract,"
				" none of which this doctype implements."
			)
		)
