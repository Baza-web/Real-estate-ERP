import re

import frappe
from frappe.model.document import Document


def slugify(value):
	value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
	return value or frappe.generate_hash(length=8)


class DevelopmentProject(Document):
	def validate(self):
		if not self.slug:
			self.slug = slugify(self.project_name)
		self.route = f"projects/{self.slug}"
		self._recompute_commercials()

	def after_insert(self):
		if not self.erpnext_project:
			project = frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": self.project_name,
					"company": self.company,
				}
			).insert(ignore_permissions=True)
			self.db_set("erpnext_project", project.name, notify=False)

	def _recompute_commercials(self):
		"""price_from/price_to roll up the Project Product computed fields.
		Never set by hand — see the field description.
		"""
		products = frappe.get_all(
			"Project Product",
			filters={"project": self.name},
			fields=["price_from", "price_to"],
		)
		priced = [p for p in products if p.price_from]
		self.price_from = min((p.price_from for p in priced), default=0)
		self.price_to = max((p.price_to for p in priced), default=0)
