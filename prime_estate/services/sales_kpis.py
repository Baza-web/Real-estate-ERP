"""Phase 6c: Sales Target vs Actual.

A Sales Target is a plain per-period record -- unlike `services.sri_lanka.
rates`'s dated-lookup pattern, a missed target for March isn't superseded
by April's; both stand on their own, so there is no `_latest()`-style
helper here, just a direct (sales_executive, period, development_project)
lookup.

actual_for_period() reads the executive's actual performance straight off
Sale Contract.owner -- the standard Frappe field already recording who
created the document -- rather than adding a new field that would just
duplicate it.
"""

import calendar
from datetime import date

import frappe
from frappe.utils import flt


def _period_bounds(period: str) -> tuple[date, date]:
	year, month = (int(part) for part in period.split("-"))
	last_day = calendar.monthrange(year, month)[1]
	return date(year, month, 1), date(year, month, last_day)


def actual_for_period(sales_executive: str, period: str, development_project: str | None = None) -> dict:
	"""Sums submitted (non-cancelled) Sale Contract.agreed_price for the
	given executive within `period` (YYYY-MM), optionally scoped to one
	Development Project, and compares it against the matching Sales Target
	-- if any. `target_amount`/`target_units`/`pct_of_target` are None
	(never a guessed 0) when no Sales Target exists yet for this exact
	executive/period/project combination.
	"""
	start, end = _period_bounds(period)
	filters = {
		"owner": sales_executive,
		"docstatus": 1,
		"contract_date": ["between", [start, end]],
	}
	if development_project:
		filters["project"] = development_project

	rows = frappe.get_all("Sale Contract", filters=filters, fields=["agreed_price"])
	actual_amount = sum(flt(row.agreed_price) for row in rows)
	actual_units = len(rows)

	target_row = frappe.db.get_value(
		"Sales Target",
		{
			"sales_executive": sales_executive,
			"period": period,
			# An unscoped Sales Target's development_project can be stored as
			# NULL or as "" depending on how the row was created -- match
			# either rather than assuming one.
			"development_project": development_project or ["in", ["", None]],
		},
		["target_amount", "target_units"],
		as_dict=True,
	)

	target_amount = flt(target_row.target_amount) if target_row else None
	target_units = target_row.target_units if target_row else None
	pct_of_target = (actual_amount / target_amount * 100) if target_amount else None

	return {
		"target_amount": target_amount,
		"actual_amount": actual_amount,
		"target_units": target_units,
		"actual_units": actual_units,
		"pct_of_target": pct_of_target,
	}
