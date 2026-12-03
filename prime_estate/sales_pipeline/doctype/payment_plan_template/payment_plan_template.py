"""Section 2's "Payment Plan Template (wraps ERPNext's Payment Terms
Template with named types)": a business-friendly classification over the
actual schedule, which is always a real Payment Terms Template.

For the two formulaic plan types (Down-payment + Monthly, 1% Monthly
Interest-free) generate_schedule() below builds that Payment Terms
Template's rows from two numbers (down_payment_percent, tenure_months)
instead of a staff member typing N rows by hand. Date-based,
Construction-milestone-linked and Custom plans are not formulaic -- their
Payment Terms Template is built/maintained the normal ERPNext way and just
linked here for classification. (Construction-milestone-linked schedules
in particular wait on Construction Milestone, which doesn't exist until a
later phase -- see docs/PHASE2_PLAN.md 2g's note -- so there is nothing to
generate for them yet.)
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

#: Only these two plan types have a formula generate_schedule() can apply.
#: The other three (Date-based, Construction-milestone-linked, Custom) are
#: free-form schedules a staff member builds by hand on a real Payment
#: Terms Template and only link here.
GENERATED_PLAN_TYPES = {"Down-payment + Monthly", "1% Monthly Interest-free"}

MONTHLY_DUE_BASIS = "Month(s) after the end of the invoice month"
IMMEDIATE_DUE_BASIS = "Day(s) after invoice date"


class PaymentPlanTemplate(Document):
	def validate(self):
		if self.plan_type in GENERATED_PLAN_TYPES:
			if not self.down_payment_percent and self.plan_type == "Down-payment + Monthly":
				frappe.throw(_("Set a Down Payment Percent for a Down-payment + Monthly plan."))
			if not self.tenure_months:
				frappe.throw(_("Set Tenure (Months) for {0}.").format(self.plan_type))
		elif not self.payment_terms_template:
			frappe.throw(
				_(
					"{0} plans don't auto-generate a schedule -- link an existing Payment Terms Template."
				).format(self.plan_type)
			)


@frappe.whitelist()
def generate_schedule(payment_plan_template: str) -> str:
	"""(Re)builds this template's Payment Terms Template from
	down_payment_percent/tenure_months. Creates the Payment Terms Template
	(named after this doc) the first time, and overwrites its rows on every
	later call -- explicit, staff-triggered (the "Generate Schedule" button),
	never a silent side effect of an unrelated save.
	"""
	doc = frappe.get_doc("Payment Plan Template", payment_plan_template)
	if doc.plan_type not in GENERATED_PLAN_TYPES:
		frappe.throw(_("{0} plans don't auto-generate a schedule.").format(doc.plan_type))

	tenure_months = cint(doc.tenure_months)
	if tenure_months <= 0:
		frappe.throw(_("Tenure (Months) must be greater than zero."))

	down_payment_percent = flt(doc.down_payment_percent)
	rows = []

	if down_payment_percent:
		rows.append(
			{
				"description": _("Down Payment"),
				"invoice_portion": down_payment_percent,
				"due_date_based_on": IMMEDIATE_DUE_BASIS,
				"credit_days": 0,
			}
		)

	if doc.plan_type == "Down-payment + Monthly":
		remaining = flt(100 - down_payment_percent, 2)
		if remaining <= 0:
			frappe.throw(
				_(
					"Down Payment Percent must be less than 100% so there's a balance to spread across the tenure."
				)
			)
		base_instalment = flt(remaining / tenure_months, 2)
		last_instalment = flt(remaining - base_instalment * (tenure_months - 1), 2)
		for month in range(1, tenure_months + 1):
			rows.append(
				{
					"description": _("Instalment {0}").format(month),
					"invoice_portion": last_instalment if month == tenure_months else base_instalment,
					"due_date_based_on": MONTHLY_DUE_BASIS,
					"credit_months": month,
				}
			)
	else:  # "1% Monthly Interest-free"
		monthly_total = flt(1.0 * tenure_months, 2)
		balance_percent = flt(100 - down_payment_percent - monthly_total, 2)
		if balance_percent < 0:
			frappe.throw(
				_(
					"{0} months at 1%/month plus a {1}% down payment comes to more than 100% --"
					" reduce the tenure or the down payment."
				).format(tenure_months, down_payment_percent)
			)
		for month in range(1, tenure_months + 1):
			rows.append(
				{
					"description": _("Instalment {0} (1%)").format(month),
					"invoice_portion": 1.0,
					"due_date_based_on": MONTHLY_DUE_BASIS,
					"credit_months": month,
				}
			)
		if balance_percent > 0:
			rows.append(
				{
					"description": _("Balance on Handover"),
					"invoice_portion": balance_percent,
					"due_date_based_on": MONTHLY_DUE_BASIS,
					# One month past the last instalment, both so it reads as
					# "due after the plan ends" and so its (due_date_based_on,
					# credit_months) pair doesn't collide with that last
					# instalment row -- Payment Terms Template rejects two
					# rows with the same due-date shape as a likely duplicate.
					"credit_months": tenure_months + 1,
				}
			)

	if doc.payment_terms_template and frappe.db.exists("Payment Terms Template", doc.payment_terms_template):
		template = frappe.get_doc("Payment Terms Template", doc.payment_terms_template)
		template.set("terms", [])
	else:
		template = frappe.new_doc("Payment Terms Template")
		template.template_name = doc.template_name

	for row in rows:
		template.append("terms", row)
	template.save(ignore_permissions=True)

	doc.db_set("payment_terms_template", template.name, update_modified=False)
	return template.name
