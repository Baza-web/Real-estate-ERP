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
		self._apply_foreign_ownership_rule()

	def _apply_foreign_ownership_rule(self):
		"""Section 3's Sri Lanka regional module, wired in: freehold land
		cannot legally be sold to foreign buyers while the active
		Foreign Ownership Rule blocks it -- read through sri_lanka.rates,
		never a hard-coded check here."""
		if self.project_type != "Land":
			return

		from prime_estate.sri_lanka import rates

		rule = rates.get_foreign_ownership_rule(self.launch_date)
		if rule and rule.block_freehold_land_to_foreigners:
			self.foreign_buyer_eligible = 0
			if not self.foreign_buyer_notes:
				self.foreign_buyer_notes = frappe._(
					"Freehold land cannot be sold to foreign buyers under current Sri Lankan regulation."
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
