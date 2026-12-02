"""Unit status machine, atomic holds and the audit log (BUILD_PROMPT 4.1, 4.2).

Every status change goes through `transition()`. It locks the unit row, checks the move is allowed
for the caller's roles, saves the unit, writes one Unit Status Log row in the same transaction and
publishes a public-safe realtime event. Editing `status` any other way is rejected by the unit's
`before_save` guard.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

MANAGERS = {"Sales Manager", "Director", "System Manager"}
SELLERS = MANAGERS | {"Sales Agent"}

# action → (allowed from-statuses, to-status, roles, reason required)
TRANSITIONS = {
	"hold": (("Available",), "Held", SELLERS, False),
	"release": (("Held",), "Available", SELLERS, False),  # agents: own hold only
	"expire": (("Held",), "Available", {"System Manager"}, False),  # scheduler
	"reserve": (("Available", "Held"), "Reserved", SELLERS, False),  # agents: Available or own hold
	"book": (("Held", "Reserved"), "Booked", MANAGERS, False),
	"sign_agreement": (("Booked",), "Agreement Signed", MANAGERS | {"Legal Officer"}, False),
	"register": (("Agreement Signed",), "Registered", {"Legal Officer", "Director", "System Manager"}, False),
	"hand_over": (("Registered",), "Handed Over", {"Projects Manager", "Director", "System Manager"}, False),
	"block": (("Available",), "Blocked", MANAGERS | {"Estate Catalogue Manager"}, True),
	"unblock": (("Blocked",), "Available", MANAGERS | {"Estate Catalogue Manager"}, False),
	"cancel": (("Held", "Reserved", "Booked", "Agreement Signed"), "Cancelled", MANAGERS, True),
	"reopen": (("Cancelled",), "Available", MANAGERS, True),
}
LABELS = {
	"hold": "Hold",
	"release": "Release hold",
	"reserve": "Reserve",
	"book": "Book",
	"sign_agreement": "Agreement signed",
	"register": "Deed registered",
	"hand_over": "Hand over",
	"block": "Block",
	"unblock": "Unblock",
	"cancel": "Cancel sale",
	"reopen": "Reopen for sale",
}
# shortest action path from Available, used by demo data and migrations
PATHS = {
	"Available": [],
	"Held": ["hold"],
	"Reserved": ["reserve"],
	"Booked": ["reserve", "book"],
	"Agreement Signed": ["reserve", "book", "sign_agreement"],
	"Registered": ["reserve", "book", "sign_agreement", "register"],
	"Handed Over": ["reserve", "book", "sign_agreement", "register", "hand_over"],
	"Blocked": ["block"],
	"Cancelled": ["reserve", "cancel"],
}


class UnitNotAvailableError(frappe.ValidationError):
	pass


def _roles():
	return set(frappe.get_roles())


def active_hold(unit):
	return frappe.db.get_value(
		"Unit Hold", {"unit": unit, "status": "Active"}, ["name", "held_by", "expires_at"], as_dict=True
	)


def allowed_actions(unit):
	"""Actions the current user may take on this unit right now (for form buttons)."""
	status = frappe.db.get_value("Property Unit", unit, "status")
	roles, user = _roles(), frappe.session.user
	hold = active_hold(unit) if status == "Held" else None
	out = []
	for action, (sources, _to, allowed, needs_reason) in TRANSITIONS.items():
		if action == "expire" or status not in sources or not (roles & allowed):
			continue
		if hold and action in ("release", "reserve") and not (roles & MANAGERS) and hold.held_by != user:
			continue
		out.append({"action": action, "label": LABELS[action], "needs_reason": needs_reason})
	return out


def transition(
	unit, action, reason=None, reference_doctype=None, reference_name=None, held_for=None, hours=None
):
	if action not in TRANSITIONS:
		frappe.throw(_("Unknown action {0}").format(action))
	sources, target, allowed, needs_reason = TRANSITIONS[action]
	roles, user = _roles(), frappe.session.user
	if not (roles & allowed):
		frappe.throw(
			_("You are not allowed to {0} units.").format(LABELS.get(action, action).lower()),
			frappe.PermissionError,
		)
	if needs_reason and not (reason or "").strip():
		frappe.throw(_("A reason is required to {0}.").format(LABELS[action].lower()))

	lock = frappe.cache.lock(frappe.cache.make_key(f"unit-status:{unit}"), timeout=20, blocking_timeout=8)
	if not lock.acquire():
		raise UnitNotAvailableError(_("Unit {0} is being updated by someone else. Try again.").format(unit))
	try:
		# row lock: concurrent transactions queue here and then see the committed status
		current = frappe.db.get_value("Property Unit", unit, "status", for_update=True)
		if current is None:
			frappe.throw(_("Unit {0} not found").format(unit), frappe.DoesNotExistError)
		if current not in sources:
			raise UnitNotAvailableError(
				_("Unit {0} is {1}, so it can't be moved to {2}.").format(unit, current, target)
			)
		hold = active_hold(unit) if current == "Held" else None
		if hold and action in ("release", "reserve") and not (roles & MANAGERS) and hold.held_by != user:
			frappe.throw(_("Unit {0} is held by {1}.").format(unit, hold.held_by), frappe.PermissionError)

		hold_name = None
		if action == "hold":
			hold_name = _create_hold(unit, held_for, reason, hours, roles, user)
		elif hold:
			end_status = {"release": "Released", "expire": "Expired", "cancel": "Released"}.get(
				action, "Converted"
			)
			frappe.db.set_value(
				"Unit Hold",
				hold.name,
				{"status": end_status, "ended_by": user, "ended_on": now_datetime(), "end_reason": reason},
			)
			hold_name = hold.name

		doc = frappe.get_doc("Property Unit", unit)
		doc.status = target
		doc.flags.via_status_machine = True
		doc.flags.ignore_permissions = True
		doc.save()

		log = frappe.get_doc(
			{
				"doctype": "Unit Status Log",
				"unit": unit,
				"project": doc.project,
				"action": action,
				"from_status": current,
				"to_status": target,
				"user": user,
				"logged_at": now_datetime(),
				"reason": reason,
				"reference_doctype": reference_doctype or ("Unit Hold" if hold_name else None),
				"reference_name": reference_name or hold_name,
			}
		)
		log.flags.ignore_permissions = True
		log.insert()
	finally:
		try:
			lock.release()
		except Exception:
			pass  # lock timed out; the row lock still protected the transition

	_publish(doc)
	return {"unit": unit, "status": target, "hold": hold_name if action == "hold" else None}


def _create_hold(unit, held_for, reason, hours, roles, user):
	settings = frappe.get_cached_doc("Estate Settings")
	limit = cint(settings.max_active_holds_per_user)
	if limit and not (roles & MANAGERS):
		if frappe.db.count("Unit Hold", {"held_by": user, "status": "Active"}) >= limit:
			frappe.throw(_("You already have {0} active holds. Release one first.").format(limit))
	hours = cint(hours) or cint(settings.hold_hours) or 48
	hold = frappe.get_doc(
		{
			"doctype": "Unit Hold",
			"unit": unit,
			"held_by": user,
			"held_for": held_for,
			"reason": reason,
			"status": "Active",
			"expires_at": add_to_date(now_datetime(), hours=hours),
		}
	)
	hold.flags.ignore_permissions = True
	hold.flags.via_status_machine = True
	return hold.insert().name


def _publish(doc):
	"""Tell open screens about the change. Only the public payload is sent."""
	from prime_estate.services.explorer import public_unit

	frappe.publish_realtime(
		"unit_status", {"project": doc.project, "unit": public_unit(doc)}, after_commit=True
	)


def expire_holds():
	"""Scheduled: return units whose hold has run out to Available."""
	due = frappe.get_all(
		"Unit Hold", filters={"status": "Active", "expires_at": ["<", now_datetime()]}, pluck="unit"
	)
	for unit in due:
		# each unit stands alone: one failure must not undo the others (and nothing is committed under test)
		frappe.db.savepoint("expire_hold")
		try:
			_as_system(lambda unit=unit: transition(unit, "expire", reason="Hold expired"))
		except Exception:
			frappe.db.rollback(save_point="expire_hold")
			frappe.log_error(title=f"Could not expire hold on {unit}")
		else:
			if not frappe.flags.in_test:
				frappe.db.commit()
	return len(due)


def _as_system(fn):
	user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		return fn()
	finally:
		frappe.set_user(user)


def advance_to(unit, status, reason="Initial data"):
	"""Walk a new unit from Available to `status` through the normal actions (demo data, imports)."""
	if not ({"System Manager"} & _roles()):
		frappe.throw(_("Only a System Manager can set an initial status."), frappe.PermissionError)
	for action in PATHS[status]:
		transition(unit, action, reason=reason)


def purge_unit(unit):
	"""Delete a unit together with its holds and log (demo teardown and tests only)."""
	if not ({"System Manager"} & _roles()):
		frappe.throw(_("Only a System Manager can purge a unit."), frappe.PermissionError)
	frappe.flags.unit_purge = True
	try:
		for dt in ("Unit Status Log", "Unit Hold"):
			for name in frappe.get_all(dt, filters={"unit": unit}, pluck="name"):
				frappe.delete_doc(dt, name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", unit, force=True, ignore_permissions=True)
	finally:
		frappe.flags.unit_purge = False
