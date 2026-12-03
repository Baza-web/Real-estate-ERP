import frappe
from frappe.model.document import Document


class ProjectProduct(Document):
	def on_update(self):
		self.recompute_price()

	def recompute_price(self):
		from prime_estate.services import pricing

		totals = pricing.product_unit_totals(self.name)
		frappe.db.set_value(
			"Project Product",
			self.name,
			{
				"total_units": totals.total_units,
				"available_units": totals.available_units,
				"price_from": totals.price_from,
				"price_to": totals.price_to,
			},
			update_modified=False,
		)
		frappe.get_cached_doc("Development Project", self.project).recompute_price()
