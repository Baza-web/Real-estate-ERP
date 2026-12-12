import frappe
from frappe.model.document import Document


class PropertyUnit(Document):
	def on_update(self):
		self._recompute_parent_product()

	def on_trash(self):
		self._recompute_parent_product(after_delete=True)

	def _recompute_parent_product(self, after_delete=False):
		frappe.get_doc("Project Product", self.project_product).recompute_from_units(
			exclude_unit=self.name if after_delete else None
		)
