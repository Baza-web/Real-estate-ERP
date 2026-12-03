import frappe
from frappe.model.document import Document


class SiteVisit(Document):
	def validate(self):
		if self.unit:
			unit_project = frappe.db.get_value("Property Unit", self.unit, "project")
			if unit_project != self.project:
				frappe.throw(
					frappe._("Unit {0} belongs to project {1}, not {2}.").format(
						self.unit, unit_project, self.project
					)
				)
