import frappe
from frappe.model.document import Document

#: Only ever changed via services.pricing.transition_quote().
STATES = ["Draft", "Pending Approval", "Approved", "Rejected"]


class UnitPriceQuote(Document):
	def validate(self):
		if self.workflow_state not in STATES:
			frappe.throw(frappe._("Invalid quote state: {0}").format(self.workflow_state))
		if self.is_new():
			self._snapshot_components()
		self.final_price = frappe.utils.flt(self.subtotal) - frappe.utils.flt(self.discount_amount)

	def _snapshot_components(self):
		"""Computed once, at creation -- a quote is a snapshot, not a live
		view, so later price-list/unit changes never silently move the
		numbers under an already-issued quote."""
		from prime_estate.services import pricing

		if not self.price_list:
			self.price_list = pricing.get_active_price_list(
				frappe.db.get_value("Property Unit", self.unit, "project")
			)
		if not self.price_list:
			frappe.throw(frappe._("Unit {0}'s project has no Active Unit Price List to quote from.").format(self.unit))

		totals = pricing.compute_price(self.unit, self.price_list)
		if not totals:
			frappe.throw(frappe._("Could not compute a price for unit {0}.").format(self.unit))

		self.update(totals)
