import frappe
from frappe.model.document import Document

#: Only ever changed via services.booking.submit_for_kyc()/confirm_booking()/
#: cancel_booking() -- this field stays read_only in the doctype and is
#: never written to directly outside them, same discipline as Property
#: Unit.status / services.unit_status.transition().
STATUSES = ["Draft", "KYC Pending", "Booked", "Cancelled"]


class UnitBooking(Document):
	def validate(self):
		if self.status not in STATUSES:
			frappe.throw(frappe._("Invalid booking status: {0}").format(self.status))
		if self.unit:
			self.project = frappe.db.get_value("Property Unit", self.unit, "project")
