frappe.ui.form.on("Unit Price Quote", {
	refresh(frm) {
		const next_states = {
			Draft: ["Pending Approval", "Approved"],
			"Pending Approval": ["Approved", "Rejected"],
			Approved: [],
			Rejected: ["Draft"],
		}[frm.doc.workflow_state] || [];

		next_states.forEach((state) => {
			frm.add_custom_button(__(state), () => {
				frappe.call({
					method: "prime_estate.services.pricing.transition_quote",
					args: { quote: frm.doc.name, new_state: state },
					freeze: true,
					error: (r) => frappe.msgprint({ message: r.message, indicator: "red" }),
					callback: () => frm.reload_doc(),
				});
			});
		});
	},
});
