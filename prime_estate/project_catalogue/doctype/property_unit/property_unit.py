import frappe
from frappe.model.document import Document

#: Phase 0's status enum. Phase 1 replaces this with a guarded machine (holds,
#: expiry, Unit Status Log) behind the same transition() entry point.
STATUSES = ["Available", "Held", "Reserved", "Booked", "Sold", "Blocked"]


class PropertyUnit(Document):
	def validate(self):
		if self.status not in STATUSES:
			frappe.throw(frappe._("Invalid unit status: {0}").format(self.status))

	def on_update(self):
		self._recompute_parents()

	def on_trash(self):
		self._recompute_parents()

	def _recompute_parents(self):
		frappe.get_cached_doc("Project Product", self.project_product).recompute_price()
