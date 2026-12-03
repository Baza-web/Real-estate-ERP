"""Phase 2d: turns a submitted Sale Contract's date-based Payment Schedule
rows into real Sales Invoices as they come due, and lets staff record a
buyer's payment allocated across that contract's own outstanding invoices,
oldest-due first.

Construction-milestone-linked plans are explicitly left alone here --
Construction Milestone doesn't exist until Phase 5, so those rows stay
un-invoiced until that phase wires them up. generate_due_invoices() reports
every contract it skipped for this reason, rather than silently doing
nothing.

Invoices credit the company's own Contract Liability account, not an Income
account -- an instalment sale is a performance-obligation liability until
Phase 4's revenue-recognition engine (Revenue Contract) says a portion of it
has actually been earned.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

DEFAULT_LEAD_DAYS = 7
INSTALMENT_ITEM_CODE = "PROPERTY-INSTALMENT"
MILESTONE_PLAN_TYPE = "Construction-milestone-linked"


def _get_or_create_instalment_item() -> str:
	"""Get-or-create the one generic, non-stock service Item every instalment
	invoice line is billed against -- same idempotent shape as
	services.portal._get_or_create_item_for_product()."""
	if frappe.db.exists("Item", INSTALMENT_ITEM_CODE):
		return INSTALMENT_ITEM_CODE

	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": INSTALMENT_ITEM_CODE,
			"item_name": "Property Sale Instalment",
			"item_group": "Services",
			"stock_uom": "Nos",
			"is_stock_item": 0,
			"include_item_in_manufacturing": 0,
		}
	).insert(ignore_permissions=True)
	return INSTALMENT_ITEM_CODE


def _get_or_create_contract_liability_account(company: str) -> str:
	"""Company.contract_liability_account (Custom Field), auto-created under
	that company's Current Liabilities group the first time this runs so no
	manual Chart of Accounts setup is required before invoicing works."""
	existing = frappe.db.get_value("Company", company, "contract_liability_account")
	if existing and frappe.db.exists("Account", existing):
		return existing

	abbr = frappe.db.get_value("Company", company, "abbr")
	account_name = f"Contract Liability - {abbr}"
	if not frappe.db.exists("Account", account_name):
		parent = frappe.db.get_value(
			"Account", {"company": company, "account_name": "Current Liabilities", "is_group": 1}
		)
		if not parent:
			frappe.throw(
				_(
					"Company {0} has no Current Liabilities account to create Contract Liability"
					" under -- set up its Chart of Accounts first."
				).format(company)
			)
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": "Contract Liability",
				"company": company,
				"parent_account": parent,
				"is_group": 0,
				"account_currency": frappe.db.get_value("Company", company, "default_currency"),
			}
		).insert(ignore_permissions=True)

	frappe.db.set_value("Company", company, "contract_liability_account", account_name)
	return account_name


def _get_company_for_contract(contract) -> str:
	project = frappe.db.get_value("Property Unit", contract.unit, "project")
	company = project and frappe.db.get_value("Development Project", project, "company")
	if not company:
		frappe.throw(_("Unit {0}'s project has no Company set -- cannot raise an invoice.").format(contract.unit))
	return company


def _is_milestone_linked(payment_plan_template: str) -> bool:
	return frappe.db.get_value("Payment Plan Template", payment_plan_template, "plan_type") == MILESTONE_PLAN_TYPE


def _invoice_schedule_row(contract, row, company: str) -> str:
	item_code = _get_or_create_instalment_item()
	liability_account = _get_or_create_contract_liability_account(company)

	invoice = frappe.new_doc("Sales Invoice")
	invoice.customer = contract.customer
	invoice.company = company
	# Explicit, not left to fall back to Global Defaults' currency (which can
	# differ from the company's own, forcing an exchange-rate lookup for a
	# same-company LKR invoice that should never need one).
	invoice.currency = frappe.db.get_value("Company", company, "default_currency")
	invoice.posting_date = nowdate()
	invoice.due_date = row.due_date
	invoice.sale_contract = contract.name
	invoice.append(
		"items",
		{
			"item_code": item_code,
			"item_name": row.description,
			"description": _("{0} -- {1} (unit {2})").format(row.description, contract.name, contract.unit),
			"qty": 1,
			"rate": flt(row.payment_amount),
			"income_account": liability_account,
			"cost_center": frappe.db.get_value("Company", company, "cost_center"),
		},
	)
	invoice.insert(ignore_permissions=True)
	invoice.submit()

	frappe.db.set_value(
		"Sale Contract Payment Schedule", row.name, "sales_invoice", invoice.name, update_modified=False
	)
	return invoice.name


def generate_due_invoices(lead_days: int | None = None) -> dict:
	"""Scheduled daily (see hooks.py). For every submitted Sale Contract
	whose Payment Plan Template isn't Construction-milestone-linked, invoices
	any not-yet-invoiced schedule row due within `lead_days` (or the
	contract's own Company.invoice_lead_days, falling back to
	DEFAULT_LEAD_DAYS). Returns a summary rather than running silently, so a
	manual `bench execute` call -- or a test -- can see exactly what
	happened and which contracts were left pending and why.
	"""
	created = []
	skipped_milestone = []

	contracts = frappe.get_all(
		"Sale Contract",
		filters={"docstatus": 1},
		fields=["name", "customer", "unit", "payment_plan_template"],
	)
	for contract_row in contracts:
		if _is_milestone_linked(contract_row.payment_plan_template):
			skipped_milestone.append(contract_row.name)
			continue

		project = frappe.db.get_value("Property Unit", contract_row.unit, "project")
		company = project and frappe.db.get_value("Development Project", project, "company")
		if not company:
			continue

		days = lead_days
		if days is None:
			days = frappe.db.get_value("Company", company, "invoice_lead_days") or DEFAULT_LEAD_DAYS
		threshold = add_days(getdate(), int(days))

		rows = frappe.get_all(
			"Sale Contract Payment Schedule",
			filters={
				"parent": contract_row.name,
				"parenttype": "Sale Contract",
				"sales_invoice": ["in", ["", None]],
				"due_date": ["<=", threshold],
			},
			fields=["name", "description", "due_date", "payment_amount"],
			order_by="due_date asc",
		)
		if not rows:
			continue

		contract = frappe.get_doc("Sale Contract", contract_row.name)
		for row in rows:
			invoice_name = _invoice_schedule_row(contract, row, company)
			created.append({"sale_contract": contract.name, "row": row.name, "sales_invoice": invoice_name})

	return {"created": created, "skipped_milestone": skipped_milestone}


def _sync_schedule_row_from_invoice(sales_invoice: str) -> None:
	rows = frappe.get_all("Sale Contract Payment Schedule", filters={"sales_invoice": sales_invoice}, pluck="name")
	if not rows:
		return

	values = frappe.db.get_value("Sales Invoice", sales_invoice, ["grand_total", "outstanding_amount"])
	if not values:
		return
	grand_total, outstanding_amount = values
	paid = flt(grand_total) - flt(outstanding_amount)
	for row_name in rows:
		frappe.db.set_value(
			"Sale Contract Payment Schedule",
			row_name,
			{"paid_amount": paid, "outstanding": flt(outstanding_amount)},
			update_modified=False,
		)


def sync_payment_entry_references(doc, method=None) -> None:
	"""doc_events hook on Payment Entry submit/cancel: keeps Sale Contract
	Payment Schedule rows' paid_amount/outstanding in sync with whatever
	invoice(s) a reconciled Payment Entry actually touched -- whether it was
	created by record_payment() below or by hand in the desk."""
	for reference in doc.references:
		if reference.reference_doctype == "Sales Invoice":
			_sync_schedule_row_from_invoice(reference.reference_name)


def clear_schedule_row_on_invoice_cancel(doc, method=None) -> None:
	"""doc_events hook on Sales Invoice on_cancel: if a raised instalment
	invoice is cancelled directly (not through a Payment Entry), free its
	schedule row so generate_due_invoices() can invoice it again instead of
	leaving it permanently un-invoiceable."""
	rows = frappe.get_all(
		"Sale Contract Payment Schedule",
		filters={"sales_invoice": doc.name},
		fields=["name", "payment_amount"],
	)
	for row in rows:
		frappe.db.set_value(
			"Sale Contract Payment Schedule",
			row.name,
			{"sales_invoice": None, "paid_amount": 0, "outstanding": flt(row.payment_amount)},
			update_modified=False,
		)


def _outstanding_invoices_oldest_first(sale_contract: str) -> list:
	invoice_names = frappe.get_all(
		"Sale Contract Payment Schedule",
		filters={"parent": sale_contract, "parenttype": "Sale Contract", "sales_invoice": ["is", "set"]},
		pluck="sales_invoice",
	)
	if not invoice_names:
		return []
	return frappe.get_all(
		"Sales Invoice",
		filters={"name": ["in", invoice_names], "docstatus": 1, "outstanding_amount": [">", 0]},
		fields=["name", "grand_total", "outstanding_amount", "due_date"],
		order_by="due_date asc",
	)


@frappe.whitelist()
def record_payment(
	sale_contract: str,
	paid_amount: float,
	mode_of_payment: str | None = None,
	reference_no: str | None = None,
	reference_date: str | None = None,
) -> str:
	"""Staff action: record a buyer's payment against a Sale Contract and
	let it settle that contract's own outstanding invoices oldest-due-first,
	instead of staff having to pick invoices by hand. Builds the Payment
	Entry the same explicit way services.booking.record_booking_fee() does
	(resolving paid_from/paid_to itself) -- this one just reconciles against
	real invoices instead of sitting unreconciled."""
	from erpnext.accounts.doctype.journal_entry.journal_entry import get_default_bank_cash_account
	from erpnext.accounts.party import get_party_account

	contract = frappe.get_doc("Sale Contract", sale_contract)
	amount = flt(paid_amount)
	if amount <= 0:
		frappe.throw(_("Payment amount must be greater than zero."))

	company = _get_company_for_contract(contract)
	outstanding_invoices = _outstanding_invoices_oldest_first(sale_contract)
	if not outstanding_invoices:
		frappe.throw(_("Sale Contract {0} has no outstanding invoices to pay against.").format(sale_contract))

	receivable_account = get_party_account("Customer", contract.customer, company)
	bank_cash = get_default_bank_cash_account(
		company, "Bank", mode_of_payment=mode_of_payment, fetch_balance=False
	) or get_default_bank_cash_account(company, "Cash", mode_of_payment=mode_of_payment, fetch_balance=False)
	if not bank_cash:
		frappe.throw(_("Company {0} has no default Bank/Cash account configured.").format(company))

	payment_entry = frappe.new_doc("Payment Entry")
	payment_entry.payment_type = "Receive"
	payment_entry.party_type = "Customer"
	payment_entry.party = contract.customer
	payment_entry.company = company
	payment_entry.paid_from = receivable_account
	payment_entry.paid_to = bank_cash.account
	payment_entry.paid_amount = amount
	payment_entry.received_amount = amount
	payment_entry.mode_of_payment = mode_of_payment
	payment_entry.reference_no = reference_no or f"{sale_contract}-{nowdate()}"
	payment_entry.reference_date = reference_date or nowdate()
	payment_entry.remarks = _("Payment for Sale Contract {0} (unit {1}).").format(sale_contract, contract.unit)

	remaining = amount
	for invoice in outstanding_invoices:
		if remaining <= 0:
			break
		allocated = min(flt(invoice.outstanding_amount), remaining)
		payment_entry.append(
			"references",
			{
				"reference_doctype": "Sales Invoice",
				"reference_name": invoice.name,
				"due_date": invoice.due_date,
				"total_amount": invoice.grand_total,
				"outstanding_amount": invoice.outstanding_amount,
				"allocated_amount": allocated,
			},
		)
		remaining -= allocated

	payment_entry.insert(ignore_permissions=True)
	payment_entry.submit()
	return payment_entry.name
