# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class UnitStatusLog(Document):
	"""Insert-only audit trail of unit status changes."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("The unit status log can't be edited."), frappe.PermissionError)

	def on_trash(self):
		if not frappe.flags.unit_purge:
			frappe.throw(_("The unit status log can't be deleted."), frappe.PermissionError)
