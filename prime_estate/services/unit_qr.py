"""Phase 6d: a printable QR code for a Property Unit's own public Explorer
page. `pyqrcode` is already present in this bench's own virtualenv (a
transitive Frappe dependency, used for 2FA setup) -- no new dependency to
add, consistent with house style.

The QR's payload is always the guest-safe /explore/<slug> route, reusing
`services/explorer.py`'s own guest-data boundary rather than a new one:
a unit that wouldn't actually resolve through `explorer.public_project()`/
`public_unit()` yet (its project unpublished or Explorer-disabled, or the
unit itself inactive) gets no QR at all, rather than one that 404s for
whoever scans it. Once the unit has a submitted Sale Contract, the URL
gains a `?contract=` param -- `get_contract_status()` below answers that
lookup the same "a buyer's own data only" way `services/portal.py` already
does, by the contract's own unguessable name alone, never a listing of
other buyers.
"""

import io

import frappe
import pyqrcode
from frappe.utils import flt
from frappe.utils.file_manager import save_file

from prime_estate.services import explorer


def _payload_url(doc) -> str | None:
	try:
		project = explorer.public_project(doc.project)
	except frappe.PermissionError:
		return None
	if not project["explorer_enabled"] or not doc.active:
		return None

	url = f"{frappe.utils.get_url()}/explore/{doc.project}?unit={doc.unit_code}"
	contract = frappe.db.get_value("Sale Contract", {"unit": doc.name, "docstatus": 1}, "name")
	if contract:
		url += f"&contract={contract}"
	return url


@frappe.whitelist()
def generate_unit_qr(unit: str) -> str | None:
	"""Renders the unit's public Explorer URL as an SVG QR code and attaches
	it to the Property Unit as a File, same attach-as-File approach
	services.unit_media.py already uses for gallery items. Returns the
	File's url, or None for a unit that wouldn't resolve through the
	guest-data boundary yet (e.g. still Draft/unpublished)."""
	doc = frappe.get_doc("Property Unit", unit)
	url = _payload_url(doc)
	if not url:
		return None

	buffer = io.BytesIO()
	pyqrcode.create(url).svg(buffer, scale=6, quiet_zone=2)

	file_doc = save_file(f"{doc.unit_code}-qr.svg", buffer.getvalue(), "Property Unit", doc.name, is_private=0)
	doc.db_set("qr_code", file_doc.file_url, update_modified=False)
	return file_doc.file_url


@frappe.whitelist(allow_guest=True)
def get_contract_status(contract: str) -> dict | None:
	"""Guest-safe lookup by a Sale Contract's own (unguessable) name --
	never a listing, never another buyer's data. Returns None for a
	cancelled or non-existent contract rather than throwing, same
	"nothing to show" shape as explorer.get_unit() uses for a 404."""
	doc = frappe.db.get_value(
		"Sale Contract",
		{"name": contract, "docstatus": 1},
		["name", "unit", "agreed_price"],
		as_dict=True,
	)
	if not doc:
		return None

	rows = frappe.get_all(
		"Sale Contract Payment Schedule",
		filters={"parent": doc.name, "parenttype": "Sale Contract"},
		fields=["due_date", "paid_amount", "outstanding"],
		order_by="due_date asc",
	)
	paid_to_date = sum(flt(r.paid_amount) for r in rows)
	next_due = next((r for r in rows if flt(r.outstanding) > 0), None)

	return {
		"contract": doc.name,
		"unit": doc.unit,
		"agreed_price": flt(doc.agreed_price),
		"paid_to_date": paid_to_date,
		"next_due_date": next_due.due_date if next_due else None,
		"next_due_amount": flt(next_due.outstanding) if next_due else None,
	}
