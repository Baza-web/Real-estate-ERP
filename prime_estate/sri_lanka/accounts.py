"""Developer accounts, tax templates and accounting dimensions for a company.

ERPNext only loads chart-of-accounts templates from its own folders, so instead of a separate
template this adds the accounts a property developer needs on top of the company's standard chart.
Everything here is idempotent.
"""

import frappe
from frappe import _

from prime_estate.sri_lanka import rates

# account name → (parent group name candidates, account type, root type)
DEVELOPER_ACCOUNTS = {
	"Customer Advances (Contract Liability)": (("Current Liabilities",), "", "Liability"),
	"Retention Payable": (("Current Liabilities",), "", "Liability"),
	"Contract Assets (Unbilled Revenue)": (("Current Assets",), "", "Asset"),
	"Output VAT Payable": (("Duties and Taxes", "Current Liabilities"), "Tax", "Liability"),
	"SSCL Payable": (("Duties and Taxes", "Current Liabilities"), "Tax", "Liability"),
	"Stamp Duty Payable": (("Duties and Taxes", "Current Liabilities"), "Tax", "Liability"),
	"Input VAT Receivable": (("Tax Assets", "Current Assets"), "Tax", "Asset"),
}
DIMENSIONS = ("Property Unit", "Building")


def setup_company(company):
	"""Add developer accounts and Sri Lankan tax templates to `company`. Returns the account names."""
	abbr = frappe.db.get_value("Company", company, "abbr")
	if not abbr:
		frappe.throw(_("Company {0} not found").format(company))
	created = {}
	for account_name, (parents, account_type, root_type) in DEVELOPER_ACCOUNTS.items():
		existing = frappe.db.get_value("Account", {"company": company, "account_name": account_name})
		if existing:
			created[account_name] = existing
			continue
		parent = next(
			(
				p
				for p in (
					frappe.db.get_value("Account", {"company": company, "account_name": n, "is_group": 1})
					for n in parents
				)
				if p
			),
			None,
		) or frappe.db.get_value(
			"Account",
			{"company": company, "root_type": root_type, "is_group": 1, "parent_account": ["is", "set"]},
		)
		if not parent:
			frappe.throw(
				_("No parent group found for {0} in {1}. Set up the chart of accounts first.").format(
					account_name, company
				)
			)
		doc = frappe.get_doc(
			{
				"doctype": "Account",
				"company": company,
				"account_name": account_name,
				"parent_account": parent,
				"account_type": account_type,
				"is_group": 0,
			}
		)
		doc.flags.ignore_permissions = True
		created[account_name] = doc.insert().name

	tax = rates.get("LK Tax Setting")
	_tax_template(
		"Sales Taxes and Charges Template",
		f"Sri Lanka VAT {tax.vat_rate:g}%",
		company,
		[
			("Output VAT Payable", "VAT", tax.vat_rate, created),
		],
	)
	_tax_template(
		"Sales Taxes and Charges Template",
		f"Sri Lanka VAT {tax.vat_rate:g}% + SSCL {tax.sscl_rate:g}%",
		company,
		[
			("SSCL Payable", "SSCL", tax.sscl_rate, created),
			("Output VAT Payable", "VAT", tax.vat_rate, created),
		],
	)
	_tax_template(
		"Purchase Taxes and Charges Template",
		f"Sri Lanka Input VAT {tax.vat_rate:g}%",
		company,
		[
			("Input VAT Receivable", "VAT", tax.vat_rate, created),
		],
	)
	return created


def _tax_template(doctype, title, company, rows):
	if frappe.db.exists(doctype, {"title": title, "company": company}):
		return
	taxes = []
	for i, (account, description, rate, created) in enumerate(rows):
		row = {
			"charge_type": "On Net Total" if i == 0 else "On Previous Row Total",
			"account_head": created[account],
			"description": description,
			"rate": rate,
		}
		if i:
			row["row_id"] = i
		if doctype.startswith("Purchase"):
			row.update({"category": "Total", "add_deduct_tax": "Add"})
		taxes.append(row)
	doc = frappe.get_doc({"doctype": doctype, "title": title, "company": company, "taxes": taxes})
	doc.flags.ignore_permissions = True
	doc.insert()


def setup_dimensions():
	"""Create the Property Unit and Building accounting dimensions so GL entries can carry them."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		make_dimension_in_accounting_doctypes,
	)

	for label in DIMENSIONS:
		name = frappe.db.get_value("Accounting Dimension", {"document_type": label})
		if not name:
			doc = frappe.get_doc({"doctype": "Accounting Dimension", "document_type": label})
			doc.flags.ignore_permissions = True
			doc.insert()
			name = doc.name
		fieldname = frappe.db.get_value("Accounting Dimension", name, "fieldname")
		# ERPNext adds the fields in a background job; make sure they exist even without a worker
		if not frappe.db.exists("Custom Field", {"dt": "GL Entry", "fieldname": fieldname}):
			make_dimension_in_accounting_doctypes(doc=frappe.get_doc("Accounting Dimension", name))
