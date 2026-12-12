frappe.ui.form.on("Sale Contract", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) {
			return;
		}
		frm.add_custom_button(__("Grant Portal Access"), () => {
			frappe.call({
				method: "prime_estate.services.portal.grant_portal_access_for_sale_contract",
				args: { sale_contract: frm.doc.name },
				freeze: true,
				callback: (r) => {
					if (!r.exc) {
						frappe.msgprint(
							r.message.already_granted
								? __("{0} already has portal access.", [r.message.user])
								: __("Portal access granted to {0}.", [r.message.user])
						);
					}
				},
			});
		});

		// Phase 2d: only meaningful once at least one schedule row has been
		// invoiced (services.invoicing.generate_due_invoices()) -- nothing to
		// allocate a payment against before that.
		if ((frm.doc.schedule || []).some((row) => row.sales_invoice)) {
			frm.add_custom_button(__("Record Payment"), () => {
				frappe.prompt(
					[
						{ fieldname: "paid_amount", label: __("Amount"), fieldtype: "Currency", reqd: 1 },
						{
							fieldname: "mode_of_payment",
							label: __("Mode of Payment"),
							fieldtype: "Link",
							options: "Mode of Payment",
						},
						{ fieldname: "reference_no", label: __("Reference No"), fieldtype: "Data" },
						{ fieldname: "reference_date", label: __("Reference Date"), fieldtype: "Date" },
					],
					(values) => {
						frappe.call({
							method: "prime_estate.services.invoicing.record_payment",
							args: { sale_contract: frm.doc.name, ...values },
							freeze: true,
							callback: (r) => {
								if (!r.exc) {
									frappe.msgprint(__("Payment Entry {0} created.", [r.message]));
									frm.reload_doc();
								}
							},
						});
					},
					__("Record Payment"),
					__("Record Payment")
				);
			});
		}

		// Phase 8b: opens a fresh Contract Cancellation form pre-filled with
		// this contract, rather than a prompt that submits straight away --
		// submitting *is* the approval step (services/cancellation.py), so
		// staff should see the computed forfeiture/refund split on the full
		// form before deciding to submit it.
		// Phase 9d: this and Transfer Unit below are higher-stakes than
		// Grant Portal Access/Record Payment on the same form, but used to
		// render with identical button styling and no confirmation step --
		// give them a distinct look and a frappe.confirm() first, same as
		// Commission Entry's "Mark Paid".
		frm.add_custom_button(__("Cancel Contract"), () => {
			frappe.confirm(
				__("This opens a new Contract Cancellation for {0}. Continue?", [frm.doc.name]),
				() => frappe.new_doc("Contract Cancellation", { sale_contract: frm.doc.name })
			);
		}).addClass("pe-desk-btn-high-stakes");

		// Phase 8c: same reasoning as Cancel Contract above -- opens a fresh
		// Unit Transfer form pre-filled with this contract (from_unit fetches
		// itself from sale_contract.unit) rather than submitting straight
		// away, so staff pick the destination unit/price on the full form.
		frm.add_custom_button(__("Transfer Unit"), () => {
			frappe.confirm(
				__("This opens a new Unit Transfer for {0}. Continue?", [frm.doc.name]),
				() => frappe.new_doc("Unit Transfer", { sale_contract: frm.doc.name })
			);
		}).addClass("pe-desk-btn-high-stakes");
	},
});
