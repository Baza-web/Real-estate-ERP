"""Phase 2c's Sale Contract: the standalone legal/financial record a buyer
signs once Unit Booking's KYC+fee flow (if any) is done. Self-contained --
it owns its own `schedule` child table (built from its Payment Plan
Template's underlying Payment Terms Template via ERPNext's own
_get_payment_terms(), rather than auto-creating a Sales Order) so a later
phase can read `schedule` directly when it starts invoicing against it.

Rule: Sale Contract never writes Property Unit.status directly -- on_submit/
on_cancel below go through services.unit_status.advance_to()/
release_to_available(), same discipline as services/booking.py.
"""

import frappe
from frappe import _
from frappe.utils import flt

from prime_estate.services import commission, unit_status


def generate_schedule(doc) -> None:
	"""Called from Sale Contract.validate() while still a draft (docstatus
	== 0): (re)builds `schedule` from Payment Plan Template + Agreed Price +
	Contract Date. Reuses ERPNext's own payment-terms arithmetic
	(_get_payment_terms()) rather than re-deriving due-date math here.
	"""
	from erpnext.controllers.accounts_controller import _get_payment_terms

	doc.set("schedule", [])
	if not (doc.payment_plan_template and doc.agreed_price and doc.contract_date):
		return

	payment_terms_template = frappe.db.get_value(
		"Payment Plan Template", doc.payment_plan_template, "payment_terms_template"
	)
	if not payment_terms_template:
		frappe.throw(
			_(
				"Payment Plan Template {0} has no generated schedule yet -- use its"
				' "Generate Schedule" button, or link an existing Payment Terms Template.'
			).format(doc.payment_plan_template)
		)

	terms = (
		_get_payment_terms(
			payment_terms_template,
			posting_date=doc.contract_date,
			grand_total=flt(doc.agreed_price),
			base_grand_total=flt(doc.agreed_price),
		)
		or []
	)

	for term in terms:
		doc.append(
			"schedule",
			{
				"description": term.description,
				"due_date": term.due_date,
				"invoice_portion": term.invoice_portion,
				"payment_amount": term.payment_amount,
				"outstanding": term.outstanding,
			},
		)


SIGNIFICANT_FINANCING_GAP_DAYS = 365


def _has_significant_financing_gap(doc) -> bool:
	"""Auto-suggestion only (docs/BUILD_PROMPT.md 4.6: "significant financing
	component when payment and transfer differ by > 12 months") -- a plain
	flag a Sales Manager can override, not a computed discounting adjustment
	(that's out of scope until whoever does the actual effective-interest-
	rate maths). Compares this contract's last scheduled payment to its
	building's project's expected completion date; `None`/missing data on
	either side means "don't guess," not "flag it."""
	from frappe.utils import date_diff, getdate

	if not doc.schedule:
		return False

	building = frappe.db.get_value("Property Unit", doc.unit, "building")
	project = building and frappe.db.get_value("Building", building, "project")
	expected_completion = project and frappe.db.get_value("Development Project", project, "expected_completion")
	if not expected_completion:
		return False

	last_due_date = max(getdate(row.due_date) for row in doc.schedule if row.due_date)
	return abs(date_diff(last_due_date, getdate(expected_completion))) > SIGNIFICANT_FINANCING_GAP_DAYS


def on_submit(doc) -> None:
	"""Books the sale: advances the unit to Agreement Signed and creates the
	Revenue Contract that services/revenue_run.py will recognise revenue
	against (Phase 5)."""
	unit_status.advance_to(doc.unit, "Agreement Signed", "Sale Contract", doc.name)

	revenue_contract = frappe.get_doc(
		{
			"doctype": "Revenue Contract",
			"sale_contract": doc.name,
			"transaction_price": doc.agreed_price,
			"significant_financing_flag": 1 if _has_significant_financing_gap(doc) else 0,
		}
	)
	revenue_contract.insert(ignore_permissions=True)
	doc.db_set("revenue_contract", revenue_contract.name, update_modified=False)

	commission.create_commission_entry(doc)


def before_cancel(doc) -> None:
	"""A Contract Cancellation is itself a submitted doc that links back to
	this contract (cancelling it is the whole point of
	services.cancellation.process() calling doc.cancel() in the first
	place), and a Sales Invoice already raised against this contract stays
	on record as historical revenue even after cancellation --
	services.cancellation.py reverses what needs reversing through its own
	Journal Entries, it never touches the invoice itself. Neither should
	block Frappe's own link-exists guard from letting the contract cancel."""
	doc.ignore_linked_doctypes = ["Contract Cancellation", "Sales Invoice"]


def on_cancel(doc) -> None:
	"""Releases the unit back toward Available and marks the Revenue
	Contract stub Cancelled -- never deleted, since it's a historical
	record. Also voids any Pending/Approved Commission Entry for this
	contract -- never one already Paid."""
	unit_status.release_to_available(doc.unit, "Sale Contract", doc.name)

	if doc.revenue_contract and frappe.db.exists("Revenue Contract", doc.revenue_contract):
		frappe.db.set_value("Revenue Contract", doc.revenue_contract, "status", "Cancelled")

	commission.void_for_contract(doc.name)
