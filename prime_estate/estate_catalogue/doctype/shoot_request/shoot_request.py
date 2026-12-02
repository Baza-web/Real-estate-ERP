# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class ShootRequest(Document):
	def validate(self):
		if not self.requested_by:
			self.requested_by = frappe.session.user
		if self.product:
			if frappe.db.get_value("Project Product", self.product, "project") != self.project:
				frappe.throw(_("Product {0} is not part of project {1}.").format(self.product, self.project))

	def after_insert(self):
		if self.assigned_to:
			from frappe.desk.form.assign_to import add as assign

			assign(
				{
					"assign_to": [self.assigned_to],
					"doctype": self.doctype,
					"name": self.name,
					"description": self.description,
					"date": self.due_date,
				}
			)
