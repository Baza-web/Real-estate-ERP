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
	},
});
