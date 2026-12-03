"""Phase 0 pricing: a plain aggregate over Property Unit.list_price.

There is no pricing engine yet (no Unit Price List, no floor-rise/view
premiums, no discount workflow) -- that is Phase 2 scope. This module only
answers "what is the cheapest/most expensive *available* unit", which is
what Development Project.price_from/price_to and Project Product.price_from/
price_to are defined to show.
"""

from collections import namedtuple

import frappe
from frappe.utils import flt

ProductTotals = namedtuple("ProductTotals", ["total_units", "available_units", "price_from", "price_to"])
PriceRange = namedtuple("PriceRange", ["price_from", "price_to"])


def product_unit_totals(project_product: str) -> ProductTotals:
	row = frappe.db.sql(
		"""
		select
			count(*) as total_units,
			sum(case when status = 'Available' then 1 else 0 end) as available_units,
			min(case when status = 'Available' then list_price end) as price_from,
			max(case when status = 'Available' then list_price end) as price_to
		from `tabProperty Unit`
		where project_product = %s and active = 1
		""",
		project_product,
		as_dict=True,
	)[0]
	return ProductTotals(
		total_units=row.total_units or 0,
		available_units=row.available_units or 0,
		price_from=flt(row.price_from),
		price_to=flt(row.price_to),
	)


def project_unit_totals(project: str) -> PriceRange:
	row = frappe.db.sql(
		"""
		select
			min(case when status = 'Available' then list_price end) as price_from,
			max(case when status = 'Available' then list_price end) as price_to
		from `tabProperty Unit`
		where project = %s and active = 1
		""",
		project,
		as_dict=True,
	)[0]
	return PriceRange(price_from=flt(row.price_from), price_to=flt(row.price_to))
