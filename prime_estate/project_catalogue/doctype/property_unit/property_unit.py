import frappe
from frappe.model.document import Document

#: Section 4.1's full status graph. Transitions between these are only ever
#: legal through services/unit_status.transition() -- this field stays
#: read_only in the doctype and is never written to directly outside it.
STATUSES = [
	"Available",
	"Held",
	"Reserved",
	"Booked",
	"Agreement Signed",
	"Registered",
	"Handed Over",
	"Blocked",
	"Cancelled",
]


class PropertyUnit(Document):
	def validate(self):
		if self.status not in STATUSES:
			frappe.throw(frappe._("Invalid unit status: {0}").format(self.status))
		self._sync_building_floor_labels()

	def on_update(self):
		self._recompute_parents()

	def on_trash(self):
		self._recompute_parents()

	def _sync_building_floor_labels(self):
		"""building_label/floor_no are kept only for structure.py and the Phase 0
		explorer bundle, which group units by those plain fields. building/floor
		(the real Links) are the source of truth; this keeps the old fields from
		drifting out of sync whenever building/floor change."""
		if self.floor:
			floor_no, building = frappe.db.get_value("Floor", self.floor, ["floor_no", "building"])
			self.floor_no = floor_no
			if not self.building:
				self.building = building
		if self.building:
			self.building_label = frappe.db.get_value("Building", self.building, "building_name")

	def _recompute_parents(self):
		frappe.get_cached_doc("Project Product", self.project_product).recompute_price()
