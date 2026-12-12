import frappe
from frappe.model.document import Document

from prime_estate.services import unit_transfer


class UnitTransfer(Document):
	def validate(self):
		unit_transfer.validate(self)

	def on_submit(self):
		unit_transfer.execute(self)

	def on_cancel(self):
		frappe.throw(
			frappe._(
				"A processed Unit Transfer cannot itself be cancelled -- it would mean moving the"
				" contract back to its old unit and re-splitting an already-regenerated schedule,"
				" neither of which this doctype implements."
			)
		)
