# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class UnitHold(Document):
	"""Created and ended only by the status machine (services/unit_status.py)."""

	def before_insert(self):
		if not self.flags.via_status_machine:
			frappe.throw(_("Use the Hold action on the unit to place a hold."), frappe.PermissionError)

	def on_trash(self):
		if not frappe.flags.unit_purge:
			frappe.throw(_("Holds are part of the audit trail and can't be deleted."), frappe.PermissionError)
