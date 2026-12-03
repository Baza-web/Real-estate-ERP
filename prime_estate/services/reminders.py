"""Phase 2e: T-7/T-1/Due/T+7/T+30 payment reminders for a submitted Sale
Contract's still-outstanding Payment Schedule rows.

Each checkpoint is a single, exact day (due_date + offset) -- if the daily
scheduler misses a day, that one checkpoint for that row is simply never
sent (acceptable for a reminder, unlike Phase 2d's invoicing). Every
checkpoint actually attempted is logged to Payment Reminder Log, keyed so
it's never sent twice even across overlapping scheduler runs.

Email and an in-app Notification Log entry (to the Sale Contract's own
owner) are the only two channels wired this phase -- WhatsApp/SMS need
WhatsApp Settings/SMS Settings and real provider credentials this
environment doesn't have, so they're a known gap (see
docs/PHASE2_PLAN.md 2e) rather than something attempted and logged as
endlessly "skipped". Wiring either up later is just one more entry in
_SENDERS/ENABLED_CHANNELS below.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, fmt_money, getdate

OFFSET_DAYS = {
	"T-7": -7,
	"T-1": -1,
	"Due": 0,
	"T+7": 7,
	"T+30": 30,
}

ENABLED_CHANNELS = ("Email", "In-App")

_OFFSET_COPY = {
	"T-7": _("is due in 7 days"),
	"T-1": _("is due tomorrow"),
	"Due": _("is due today"),
	"T+7": _("is now 7 days overdue"),
	"T+30": _("is now 30 days overdue"),
}


def _reminder_copy(contract, row, offset: str) -> tuple[str, str]:
	subject = _("{0}: {1} instalment {2}").format(contract.name, row.description, _OFFSET_COPY[offset])
	message = _(
		"Sale Contract {0} ({1}) -- {2} of {3} {4} (due {5}). Outstanding on this instalment: {6}."
	).format(
		contract.name,
		contract.unit,
		row.description,
		fmt_money(row.payment_amount, currency="LKR"),
		_OFFSET_COPY[offset],
		row.due_date,
		fmt_money(row.outstanding, currency="LKR"),
	)
	return subject, message


def _send_email(contract, row, offset: str) -> tuple[str, str, str | None]:
	email = frappe.db.get_value("Customer", contract.customer, "email_id")
	if not email:
		return "Failed", "", _("Customer {0} has no primary contact email.").format(contract.customer)

	subject, message = _reminder_copy(contract, row, offset)
	frappe.sendmail(recipients=[email], subject=subject, message=message, now=True)
	return "Sent", email, None


def _send_in_app(contract, row, offset: str) -> tuple[str, str, str | None]:
	subject, _message = _reminder_copy(contract, row, offset)
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"type": "Alert",
			"subject": subject,
			"for_user": contract.owner,
			"document_type": "Sale Contract",
			"document_name": contract.name,
		}
	).insert(ignore_permissions=True)
	return "Sent", contract.owner, None


_SENDERS = {
	"Email": _send_email,
	"In-App": _send_in_app,
}


def send_due_reminders() -> dict:
	"""Scheduled daily (see hooks.py). Returns a summary -- {"sent": [...],
	"failed": [...]} -- for a manual `bench execute` call or a test to see
	exactly what happened, same shape of visibility as
	services.invoicing.generate_due_invoices()."""
	today = getdate()
	sent = []
	failed = []

	contract_names = frappe.get_all("Sale Contract", filters={"docstatus": 1}, pluck="name")
	for contract_name in contract_names:
		contract = frappe.get_doc("Sale Contract", contract_name)
		for row in contract.schedule:
			if flt(row.outstanding) <= 0:
				continue  # Already settled -- nothing to remind about.

			for offset, days in OFFSET_DAYS.items():
				if add_days(getdate(row.due_date), days) != today:
					continue

				for channel in ENABLED_CHANNELS:
					idempotency_key = f"{row.name}|{offset}|{channel}"
					if frappe.db.exists("Payment Reminder Log", {"idempotency_key": idempotency_key}):
						continue

					try:
						status, recipient, detail = _SENDERS[channel](contract, row, offset)
					except Exception as exc:  # One bad reminder must never block the rest.
						status, recipient, detail = "Failed", "", str(exc)

					frappe.get_doc(
						{
							"doctype": "Payment Reminder Log",
							"sale_contract": contract.name,
							"schedule_row": row.name,
							"due_date": row.due_date,
							"offset": offset,
							"channel": channel,
							"status": status,
							"recipient": recipient,
							"detail": detail,
							"idempotency_key": idempotency_key,
						}
					).insert(ignore_permissions=True)

					entry = {
						"sale_contract": contract.name,
						"row": row.name,
						"offset": offset,
						"channel": channel,
					}
					(sent if status == "Sent" else failed).append(entry)

	return {"sent": sent, "failed": failed}
