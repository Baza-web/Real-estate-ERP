import frappe
from frappe.model.document import Document
from frappe.utils import flt


class BillofQuantities(Document):
	def validate(self):
		for item in self.items:
			if item.cost_code and frappe.db.get_value("Cost Code", item.cost_code, "building") != self.building:
				frappe.throw(
					frappe._("BOQ Item's Cost Code {0} does not belong to Building {1}.").format(item.cost_code, self.building)
				)
			item.amount = flt(item.quantity) * flt(item.rate)

		self.total_budget = sum(flt(item.amount) for item in self.items)
