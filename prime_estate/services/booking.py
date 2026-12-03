"""Phase 2b's sales pipeline scaffolding: Unit Booking's KYC + booking-fee
flow, and the Property Unit status moves it drives.

Rule: Unit Booking.status/kyc_verified/booking_fee_payment_entry only ever
change through the functions below -- never a direct field write -- same
discipline as Property Unit.status / services.unit_status.transition().
None of these functions call frappe.db.commit() themselves, same as every
other service in this app.

Unit Booking never writes Property Unit.status directly either: every move
goes through services.unit_status.transition() (via its shared
advance_to()/release_to_available() helpers, which walk
unit_status.COMMITTED_SALE_PATH one hop at a time), which is what actually
guards against two bookings racing for the same unit. This module only
decides *which* transitions a booking action implies -- a Unit Booking
itself never pushes a unit past "Booked"; Agreement Signed onward is the
Sale Contract phase's job.
"""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from prime_estate.services import unit_status

DOC_TRANSITIONS: dict[str, set[str]] = {
	"Draft": {"KYC Pending", "Cancelled"},
	"KYC Pending": {"Booked", "Cancelled"},
	"Booked": {"Cancelled"},
	"Cancelled": set(),
}

KYC_FIELDS = ("kyc_full_name", "kyc_nic_or_passport", "kyc_address", "kyc_document")


def _require_transition(doc, new_status: str) -> None:
	if new_status not in DOC_TRANSITIONS.get(doc.status, set()):
		frappe.throw(_("Cannot move booking {0} from {1} to {2}.").format(doc.name, doc.status, new_status))


@frappe.whitelist()
def submit_for_kyc(booking: str) -> None:
	"""Draft -> KYC Pending: every KYC field is filled, and the unit moves
	onto (or further along) the committed-sale path as far as Reserved --
	a firmer hold than a plain timed Held, since a prospect has now handed
	over identity documents."""
	doc = frappe.get_doc("Unit Booking", booking)
	_require_transition(doc, "KYC Pending")

	missing = [f for f in KYC_FIELDS if not doc.get(f)]
	if missing:
		frappe.throw(_("Fill in all KYC fields before submitting: {0}").format(", ".join(missing)))

	unit_status.advance_to(doc.unit, "Reserved", "Unit Booking", doc.name)

	doc.kyc_verified = 1
	doc.status = "KYC Pending"
	doc.save(ignore_permissions=True)


@frappe.whitelist()
def record_booking_fee(
	booking: str,
	mode_of_payment: str | None = None,
	reference_no: str | None = None,
	reference_date: str | None = None,
) -> str:
	"""Books the fee as an advance Payment Entry against the customer --
	unreconciled, since there's no Sales Invoice yet for it to settle
	against (that's Phase 2d, once a Sale Contract exists). Returns the new
	Payment Entry's name.
	"""
	from erpnext.accounts.doctype.journal_entry.journal_entry import get_default_bank_cash_account
	from erpnext.accounts.party import get_party_account

	doc = frappe.get_doc("Unit Booking", booking)
	if doc.status == "Cancelled":
		frappe.throw(_("Booking {0} is cancelled.").format(doc.name))
	if doc.booking_fee_payment_entry:
		frappe.throw(
			_("Booking {0} already has a booking fee recorded: {1}.").format(
				doc.name, doc.booking_fee_payment_entry
			)
		)
	if not doc.booking_fee_amount:
		frappe.throw(_("Set a Booking Fee Amount first."))

	project = doc.project or frappe.db.get_value("Property Unit", doc.unit, "project")
	company = frappe.db.get_value("Development Project", project, "company")
	if not company:
		frappe.throw(_("Development Project {0} has no Company set.").format(project))

	mode_of_payment = mode_of_payment or doc.mode_of_payment
	receivable_account = get_party_account("Customer", doc.customer, company)
	bank_cash = get_default_bank_cash_account(
		company, "Bank", mode_of_payment=mode_of_payment, fetch_balance=False
	) or get_default_bank_cash_account(company, "Cash", mode_of_payment=mode_of_payment, fetch_balance=False)
	if not bank_cash:
		frappe.throw(_("Company {0} has no default Bank/Cash account configured.").format(company))

	amount = flt(doc.booking_fee_amount)
	payment_entry = frappe.get_doc(
		{
			"doctype": "Payment Entry",
			"payment_type": "Receive",
			"party_type": "Customer",
			"party": doc.customer,
			"company": company,
			"paid_from": receivable_account,
			"paid_to": bank_cash.account,
			"paid_amount": amount,
			"received_amount": amount,
			"mode_of_payment": mode_of_payment,
			"reference_no": reference_no or doc.name,
			"reference_date": reference_date or nowdate(),
			"remarks": _("Booking fee for Unit Booking {0} (unit {1}).").format(doc.name, doc.unit),
		}
	)
	payment_entry.insert(ignore_permissions=True)
	payment_entry.submit()

	doc.db_set("booking_fee_payment_entry", payment_entry.name, update_modified=False)
	if mode_of_payment and not doc.mode_of_payment:
		doc.db_set("mode_of_payment", mode_of_payment, update_modified=False)
	return payment_entry.name


@frappe.whitelist()
def confirm_booking(booking: str) -> None:
	"""KYC Pending -> Booked: requires KYC already verified and the fee
	already recorded, then pushes the unit the rest of the way to Booked."""
	doc = frappe.get_doc("Unit Booking", booking)
	_require_transition(doc, "Booked")

	if not doc.kyc_verified:
		frappe.throw(_("Booking {0}'s KYC hasn't been verified yet.").format(doc.name))
	if not doc.booking_fee_payment_entry:
		frappe.throw(_("Booking {0} has no booking fee recorded yet.").format(doc.name))

	unit_status.advance_to(doc.unit, "Booked", "Unit Booking", doc.name)

	doc.status = "Booked"
	doc.save(ignore_permissions=True)


@frappe.whitelist()
def cancel_booking(booking: str, reason: str | None = None) -> None:
	"""Draft/KYC Pending/Booked -> Cancelled: releases the unit back to
	Available if this booking had moved it off Available, and leaves it
	alone otherwise (e.g. a Draft booking that never touched the unit's
	status yet)."""
	doc = frappe.get_doc("Unit Booking", booking)
	_require_transition(doc, "Cancelled")

	unit_status.release_to_available(doc.unit, "Unit Booking", doc.name)

	doc.status = "Cancelled"
	if reason:
		doc.notes = ((doc.notes or "") + "\n" if doc.notes else "") + _("Cancelled: {0}").format(reason)
	doc.save(ignore_permissions=True)
