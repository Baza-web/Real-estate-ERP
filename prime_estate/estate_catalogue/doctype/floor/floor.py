# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class Floor(Document):
	def autoname(self):
		self.name = f"{self.building}-F{int(self.floor_number)}"

	def validate(self):
		if not self.label:
			self.label = f"Floor {int(self.floor_number)}"
		self.project = frappe.db.get_value("Building", self.building, "project")
		if frappe.db.exists(
			"Floor", {"building": self.building, "floor_number": self.floor_number, "name": ["!=", self.name]}
		):
			frappe.throw(_("Floor {0} already exists in {1}.").format(self.floor_number, self.building))
