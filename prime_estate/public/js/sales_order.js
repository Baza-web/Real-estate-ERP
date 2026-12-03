frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1 || !frm.doc.property_unit || !frm.doc.contact_email) {
			return;
		}

		frm.add_custom_button(__("Grant Portal Access"), () => {
			frappe.call({
				method: "prime_estate.services.portal.grant_portal_access",
				args: { sales_order: frm.doc.name },
				freeze: true,
				callback: (r) => {
					if (!r.message) {
						return;
					}
					const msg = r.message.already_granted
						? __("{0} already has portal access.", [r.message.user])
						: __("Portal access granted to {0}.", [r.message.user]);
					frappe.msgprint(msg);
				},
			});
		});
	},
});
