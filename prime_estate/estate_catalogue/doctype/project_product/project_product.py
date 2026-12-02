# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from prime_estate.services.pricing import refresh_product, refresh_project


class ProjectProduct(Document):
	def autoname(self):
		self.product_code = clean_code(self.product_code)
		self.name = f"{self.project}-{self.product_code}"

	def validate(self):
		self.product_code = clean_code(self.product_code)
		for low, high in (
			("carpet_area_min", "carpet_area_max"),
			("internal_area_min", "internal_area_max"),
			("super_area_min", "super_area_max"),
			("plot_extent_min", "plot_extent_max"),
		):
			if flt(self.get(low)) and flt(self.get(high)) and flt(self.get(low)) > flt(self.get(high)):
				frappe.throw(
					_("{0} can't be more than {1}.").format(
						self.meta.get_label(low), self.meta.get_label(high)
					)
				)
		if self.category == "Plot" and (self.bedrooms or self.bathrooms):
			frappe.throw(_("A Plot product can't have bedrooms or bathrooms."))
		defaults = [o for o in self.finish_options if o.is_default]
		categories = [o.category or "" for o in defaults]
		if len(categories) != len(set(categories)):
			frappe.throw(_("Only one default finish option per category."))
		if self.floor_plan_model:
			try:
				frappe.parse_json(self.floor_plan_model)
			except Exception:
				frappe.throw(_("Floor Plan Model must be valid JSON."))

	def on_update(self):
		if not self.flags.in_insert:
			refresh_product(self.name)
		refresh_project(self.project)


def clean_code(code):
	code = re.sub(r"[^A-Za-z0-9]+", "", (code or "").upper())
	if not code:
		frappe.throw(_("Product code is required (letters and numbers only)."))
	return code
