"""Rule: unit status changes only ever go through transition() below --
never write Property Unit.status directly.

Section 4.1's full state graph, guarded (Section 4.2) by:
  1. a Redis lock per unit, as a fast guard against piling up many MySQL
     connections all blocking on the same row at once;
  2. `frappe.db.get_value(..., for_update=True)` -- a real DB row lock, which
     is what actually guarantees only one writer wins when several requests
     race for the same unit.

transition() never calls frappe.db.commit() itself -- same as every other
service in this app, committing is the caller's job (the request/job
lifecycle, or a test that specifically needs the write to be visible to
another DB connection, e.g. the concurrent-holds test).
"""

import frappe

from prime_estate.project_catalogue.doctype.property_unit.property_unit import STATUSES

#: Section 4.1: Available -> Held -> Reserved -> Booked -> Agreement Signed ->
#: Registered -> Handed Over, plus Blocked and Cancelled -> Available. Only
#: the active sales pipeline (Held/Reserved/Booked/Agreement Signed) can be
#: cancelled; once Registered (title transferred), it cannot.
TRANSITIONS: dict[str, set[str]] = {
	"Available": {"Held", "Blocked"},
	"Held": {"Reserved", "Available", "Cancelled"},
	"Reserved": {"Booked", "Cancelled"},
	"Booked": {"Agreement Signed", "Cancelled"},
	"Agreement Signed": {"Registered", "Cancelled"},
	"Registered": {"Handed Over"},
	"Handed Over": set(),
	"Blocked": {"Available"},
	"Cancelled": {"Available"},
}

#: The committed-sale path a booking/contract walks a unit along, one
#: transition() hop at a time -- shared by services/booking.py (which only
#: ever walks as far as "Booked") and services/sale_contract.py (which walks
#: one hop further, to "Agreement Signed").
COMMITTED_SALE_PATH = ["Available", "Held", "Reserved", "Booked", "Agreement Signed"]

#: Default soft-hold window when the caller doesn't specify one.
DEFAULT_HOLD_MINUTES = 15

#: Auto-expiry safety net on the Redis lock itself (in case a holder crashes
#: mid-transition without releasing it) and how long a caller waits for the
#: lock before being told the unit is busy.
LOCK_TIMEOUT_SECONDS = 10
LOCK_BLOCKING_TIMEOUT_SECONDS = 15


def transition(
	unit: str,
	new_status: str,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	hold_minutes: int | None = None,
	hold_reason: str | None = None,
	held_by: str | None = None,
) -> None:
	if new_status not in STATUSES:
		frappe.throw(frappe._("Invalid unit status: {0}").format(new_status))

	lock = frappe.cache.lock(frappe.cache.make_key(f"unit-hold:{unit}"), timeout=LOCK_TIMEOUT_SECONDS)
	if not lock.acquire(blocking=True, blocking_timeout=LOCK_BLOCKING_TIMEOUT_SECONDS):
		frappe.throw(frappe._("This unit is being updated by someone else right now. Please try again."))

	try:
		row = frappe.db.get_value("Property Unit", unit, ["status", "project"], for_update=True, as_dict=True)
		if row is None:
			frappe.throw(frappe._("Unit {0} does not exist.").format(unit))

		current_status = row.status
		if new_status not in TRANSITIONS.get(current_status, set()):
			frappe.throw(
				frappe._("Cannot move unit {0} from {1} to {2}.").format(unit, current_status, new_status)
			)

		updates = {"status": new_status}
		if new_status == "Held":
			updates["held_by"] = held_by or frappe.session.user
			updates["hold_expiry"] = frappe.utils.add_to_date(
				frappe.utils.now_datetime(), minutes=hold_minutes or DEFAULT_HOLD_MINUTES
			)
			updates["hold_reason"] = hold_reason
		else:
			updates["held_by"] = None
			updates["hold_expiry"] = None
			updates["hold_reason"] = None

		frappe.db.set_value("Property Unit", unit, updates)
		frappe.get_doc("Property Unit", unit)._recompute_parents()

		frappe.get_doc(
			{
				"doctype": "Unit Status Log",
				"unit": unit,
				"old_status": current_status,
				"new_status": new_status,
				"reference_doctype": reference_doctype,
				"reference_name": reference_name,
				"user": frappe.session.user,
			}
		).insert(ignore_permissions=True)

		frappe.publish_realtime(
			"unit_status",
			{
				"unit": unit,
				"project": row.project,
				"old_status": current_status,
				"new_status": new_status,
			},
		)

		# A plain integer counter, not a timestamp: two transitions inside the
		# same second would be indistinguishable by modified-time alone, and
		# this is read by services/explorer.get_version() for guests polling
		# every ~4s. Raw redis incr/get (not frappe.cache.set_value/get_value,
		# which pickle) since this value never needs to be anything but an int.
		frappe.cache.incr(frappe.cache.make_key(f"explorer-version:{row.project}"))
	finally:
		try:
			lock.release()
		except Exception:
			# Already expired (LOCK_TIMEOUT_SECONDS) or already released --
			# either way there's nothing left to clean up.
			pass


def advance_to(unit: str, target: str, reference_doctype: str, reference_name: str) -> None:
	"""Walks COMMITTED_SALE_PATH forward from wherever `unit` currently sits
	to `target`, one guarded transition() call per hop -- e.g. a unit already
	Reserved moving to Agreement Signed goes Reserved -> Booked -> Agreement
	Signed, not a single illegal jump."""
	current = frappe.db.get_value("Property Unit", unit, "status")
	if current not in COMMITTED_SALE_PATH or target not in COMMITTED_SALE_PATH:
		frappe.throw(frappe._("Unit {0} is {1}, which can't move toward {2}.").format(unit, current, target))

	start, end = COMMITTED_SALE_PATH.index(current), COMMITTED_SALE_PATH.index(target)
	if start > end:
		frappe.throw(frappe._("Unit {0} is already past {1} (it's {2}).").format(unit, target, current))

	for step in COMMITTED_SALE_PATH[start + 1 : end + 1]:
		transition(unit, step, reference_doctype=reference_doctype, reference_name=reference_name)


def release_to_available(unit: str, reference_doctype: str, reference_name: str) -> None:
	"""The reverse of advance_to(), for cancelling a booking/contract. Held
	allows a direct hop back to Available; anything further along
	(Reserved/Booked/Agreement Signed) doesn't (Section 4.1's graph), so
	those detour through Cancelled first, same as a Held hold's own expiry
	path. Available/Blocked/anything else: the caller doesn't own the unit's
	current state, so there's nothing to release."""
	current = frappe.db.get_value("Property Unit", unit, "status")
	if current == "Held":
		transition(unit, "Available", reference_doctype=reference_doctype, reference_name=reference_name)
	elif current in ("Reserved", "Booked", "Agreement Signed"):
		transition(unit, "Cancelled", reference_doctype=reference_doctype, reference_name=reference_name)
		transition(unit, "Available", reference_doctype=reference_doctype, reference_name=reference_name)


def expire_holds() -> None:
	"""scheduler_events['cron']['*/5 * * * *']: release any Held unit whose
	hold_expiry has passed back to Available."""
	expired = frappe.get_all(
		"Property Unit",
		filters={"status": "Held", "hold_expiry": ["<", frappe.utils.now_datetime()]},
		pluck="name",
	)
	for unit in expired:
		try:
			transition(unit, "Available")
		except frappe.ValidationError:
			# Status moved on (e.g. to Reserved) between the query above and
			# this call -- nothing to expire anymore.
			continue
