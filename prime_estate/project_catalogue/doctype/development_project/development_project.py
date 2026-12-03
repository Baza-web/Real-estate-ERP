import re

import frappe
from frappe.model.document import Document

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class DevelopmentProject(Document):
	def validate(self):
		self.slug = (self.slug or "").strip().lower()
		if not SLUG_PATTERN.match(self.slug or ""):
			frappe.throw(
				frappe._("Slug must be lowercase letters, numbers and hyphens only, e.g. {0}").format(
					"<code>yolo-homes</code>"
				)
			)

	def before_insert(self):
		self._create_erp_project()

	def _create_erp_project(self):
		"""Create and link a standard ERPNext Project (1:1) so later phases
		(construction, budgets, tasks) have somewhere to hang their work.
		Phase 0 does not use Project's own task/Gantt features."""
		if self.erp_project or not self.company:
			return
		project = frappe.new_doc("Project")
		project.project_name = f"{self.project_name} ({self.slug})"
		project.company = self.company
		project.status = "Open"
		project.insert(ignore_permissions=True)
		self.erp_project = project.name

	def on_update(self):
		self.recompute_price()

	def recompute_price(self):
		from prime_estate.services import pricing, structure

		totals = pricing.project_unit_totals(self.name)
		structure_counts = structure.project_counts(self.name)
		frappe.db.set_value(
			"Development Project",
			self.name,
			{
				"price_from": totals.price_from,
				"price_to": totals.price_to,
				"total_units": structure_counts.total_units,
				"available_units": structure_counts.available_units,
			},
			update_modified=False,
		)
