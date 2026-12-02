# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class GalleryCollection(Document):
	def validate(self):
		seen = set()
		for row in self.items:
			if row.gallery_item in seen:
				frappe.throw(
					_("Row {0}: {1} is already in this collection.").format(row.idx, row.gallery_item)
				)
			seen.add(row.gallery_item)
			if self.project:
				item_project = frappe.db.get_value("Gallery Item", row.gallery_item, "project")
				if item_project != self.project:
					frappe.throw(
						_("Row {0}: {1} belongs to project {2}.").format(
							row.idx, row.gallery_item, item_project
						)
					)
