"""Phase 8c: Unit Transfer -- docs/BUILD_PROMPT.md 4.4.6: "Transfer: move
contract to new unit, carry receipts, regenerate schedule."

Submitting a Unit Transfer *is* the approval step, same pattern as Contract
Cancellation (services/cancellation.py) and every other approval-shaped flow
in this app: validate() computes/checks on every draft save, execute() runs
once on submit and does the whole sequence in one request.
"""

import frappe
from frappe import _
from frappe.utils import flt

from prime_estate.services import sale_contract, unit_status


def validate(doc) -> None:
	"""Called from Unit Transfer.validate() on every save, draft or not."""
	if not doc.to_unit:
		return

	if doc.to_unit == doc.from_unit:
		frappe.throw(_("Transfer to the same unit ({0}) makes no sense.").format(doc.to_unit))

	to_unit_status, to_unit_active = frappe.db.get_value("Property Unit", doc.to_unit, ["status", "active"])
	if to_unit_status != "Available" or not to_unit_active:
		frappe.throw(
			_("Unit {0} must be an active, Available unit to transfer into -- it's {1}.").format(
				doc.to_unit, to_unit_status
			)
		)

	if doc.new_agreed_price:
		contract = frappe.get_doc("Sale Contract", doc.sale_contract)
		invoiced_total = sum(flt(row.payment_amount) for row in contract.schedule if row.sales_invoice)
		if flt(doc.new_agreed_price) < invoiced_total:
			frappe.throw(
				_("New Agreed Price ({0}) can't be less than what's already been invoiced ({1}).").format(
					doc.new_agreed_price, invoiced_total
				)
			)


def _regenerate_unpaid_tail(contract, new_agreed_price: float, transfer_date) -> None:
	"""Deletes every Payment Schedule row that hasn't been invoiced yet and
	rebuilds them from sale_contract.generate_schedule()'s own machinery --
	against whatever of the (possibly new) agreed price is left once the
	already-invoiced rows' own totals are carried forward untouched. A row
	with a sales_invoice is never touched: what's already been invoiced/
	paid against the old unit stays invoiced/paid exactly as it was."""
	invoiced_total = sum(flt(row.payment_amount) for row in contract.schedule if row.sales_invoice)
	remaining = flt(new_agreed_price) - invoiced_total

	frappe.db.delete(
		"Sale Contract Payment Schedule",
		{"parent": contract.name, "parenttype": "Sale Contract", "sales_invoice": ["in", ["", None]]},
	)

	if remaining <= 0:
		return

	# A throwaway, never-inserted Sale Contract just to reuse generate_
	# schedule()'s own payment-terms arithmetic against the remaining
	# balance, scheduled from the transfer date forward rather than
	# backdated to the original contract_date.
	scratch = frappe.new_doc("Sale Contract")
	scratch.payment_plan_template = contract.payment_plan_template
	scratch.agreed_price = remaining
	scratch.contract_date = transfer_date
	sale_contract.generate_schedule(scratch)

	base_idx = frappe.db.count("Sale Contract Payment Schedule", {"parent": contract.name})
	for i, row in enumerate(scratch.schedule, start=1):
		frappe.get_doc(
			{
				"doctype": "Sale Contract Payment Schedule",
				"parent": contract.name,
				"parenttype": "Sale Contract",
				"parentfield": "schedule",
				"idx": base_idx + i,
				"description": row.description,
				"due_date": row.due_date,
				"invoice_portion": row.invoice_portion,
				"payment_amount": row.payment_amount,
				"outstanding": row.outstanding,
			}
		).insert(ignore_permissions=True)


def execute(doc) -> None:
	"""Called from Unit Transfer.on_submit() -- submitting is the approval
	step. Leaves the old unit's Unit Booking record untouched (still
	Booked) -- same documented gotcha as Sale Contract cancellation:
	nothing here deletes or re-points it."""
	contract = frappe.get_doc("Sale Contract", doc.sale_contract)

	unit_status.release_to_available(doc.from_unit, "Unit Transfer", doc.name)
	unit_status.advance_to(doc.to_unit, "Agreement Signed", "Unit Transfer", doc.name)

	contract.db_set("unit", doc.to_unit)
	new_agreed_price = flt(doc.new_agreed_price) if doc.new_agreed_price else flt(contract.agreed_price)
	if doc.new_agreed_price:
		contract.db_set("agreed_price", new_agreed_price)

	_regenerate_unpaid_tail(contract, new_agreed_price, doc.transfer_date)

	if contract.revenue_contract and frappe.db.exists("Revenue Contract", contract.revenue_contract):
		# Not submittable (docstatus always 0), so a plain save() always
		# re-fetches unit (from sale_contract.unit) and building (from
		# unit.building) fresh via Frappe's own fetch_from machinery --
		# cumulative_revenue_recognized/cumulative_cost_of_sales_recognized
		# are untouched fields, so they carry forward unchanged.
		frappe.get_doc("Revenue Contract", contract.revenue_contract).save(ignore_permissions=True)
