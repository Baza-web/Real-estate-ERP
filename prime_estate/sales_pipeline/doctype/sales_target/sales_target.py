import re

import frappe
from frappe import _
from frappe.model.document import Document

PERIOD_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class SalesTarget(Document):
	def validate(self):
		if not PERIOD_PATTERN.match(self.period or ""):
			frappe.throw(_("Period must be in YYYY-MM format, e.g. 2026-12."))
