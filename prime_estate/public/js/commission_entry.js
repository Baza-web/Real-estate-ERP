frappe.ui.form.on("Commission Entry", {
	refresh(frm) {
		if (frm.doc.status === "Pending") {
			frm.add_custom_button(__("Approve"), () => {
				frappe.call({
					method: "prime_estate.services.commission.approve",
					args: { commission_entry: frm.doc.name },
					freeze: true,
					callback: (r) => {
						if (!r.exc) {
							frm.reload_doc();
						}
					},
				});
			});
		}

		if (frm.doc.status === "Approved") {
			frm.add_custom_button(__("Mark Paid"), () => {
				frappe.confirm(__("Post the commission payment and mark this entry Paid?"), () => {
					frappe.call({
						method: "prime_estate.services.commission.mark_paid",
						args: { commission_entry: frm.doc.name },
						freeze: true,
						callback: (r) => {
							if (!r.exc) {
								frappe.msgprint(__("Journal Entry {0} created.", [r.message]));
								frm.reload_doc();
							}
						},
					});
				});
			});
		}
	},
});
