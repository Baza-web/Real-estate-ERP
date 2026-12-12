import frappe
from frappe.model.document import Document


class ProjectProduct(Document):
	def before_save(self):
		self._apply_computed_stock(frappe._dict())

	def recompute_from_units(self, exclude_unit=None):
		"""Recompute price_from/price_to/total_units/available_units from Property Unit.

		Called by Property Unit whenever a unit under this product is created, changed
		or deleted (see property_unit.py). Never set these fields by hand — per the
		build spec, price-from/price-to are always computed, never typed.
		"""
		filters = {"project_product": self.name}
		units = frappe.get_all(
			"Property Unit", filters=filters, fields=["name", "status", "list_price"]
		)
		if exclude_unit:
			units = [u for u in units if u.name != exclude_unit]

		self._apply_computed_stock(frappe._dict(units=units))
		self.db_set(
			{
				"price_from": self.price_from,
				"price_to": self.price_to,
				"total_units": self.total_units,
				"available_units": self.available_units,
			},
			notify=False,
		)
		frappe.get_doc("Development Project", self.project).save(ignore_permissions=True)

	def _apply_computed_stock(self, ctx):
		units = ctx.get("units")
		if units is None:
			units = frappe.get_all(
				"Property Unit",
				filters={"project_product": self.name},
				fields=["name", "status", "list_price"],
			)

		available = [u for u in units if u.status == "Available"]
		priced = available or units

		self.total_units = len(units)
		self.available_units = len(available)
		self.price_from = min((u.list_price for u in priced), default=0)
		self.price_to = max((u.list_price for u in priced), default=0)
