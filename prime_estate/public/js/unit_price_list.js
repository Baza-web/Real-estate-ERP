frappe.ui.form.on("Unit Price List", {
	refresh(frm) {
		const next_states = {
			Draft: ["Pending Approval"],
			"Pending Approval": ["Active", "Draft"],
			Active: ["Superseded"],
			Superseded: [],
		}[frm.doc.workflow_state] || [];

		next_states.forEach((state) => {
			frm.add_custom_button(__(state === "Active" ? "Approve & Activate" : state), () => {
				const go = () => {
					frappe.call({
						method: "prime_estate.services.pricing.transition_list",
						args: { price_list: frm.doc.name, new_state: state },
						freeze: true,
						callback: () => frm.reload_doc(),
					});
				};
				if (state === "Active") {
					frappe.confirm(
						__("This recomputes list_price for every unit in {0} right now. Continue?", [frm.doc.project]),
						go
					);
				} else {
					go();
				}
			});
		});
	},
});
