# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class Building(Document):
	def autoname(self):
		self.name = f"{self.project}-{self.building_name.strip()}"

	def validate(self):
		self.building_name = self.building_name.strip()
		if frappe.db.exists(
			"Building",
			{"project": self.project, "building_name": self.building_name, "name": ["!=", self.name]},
		):
			frappe.throw(_("{0} already exists in {1}.").format(self.building_name, self.project))
