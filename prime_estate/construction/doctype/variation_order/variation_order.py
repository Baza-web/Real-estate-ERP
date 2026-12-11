import frappe
from frappe.model.document import Document
from frappe.utils import flt


class VariationOrder(Document):
	def validate(self):
		if frappe.db.get_value("Cost Code", self.cost_code, "building") != self.building:
			frappe.throw(frappe._("Cost Code {0} does not belong to Building {1}.").format(self.cost_code, self.building))

		self.revised_amount = flt(self.revised_quantity) * flt(self.revised_rate)
