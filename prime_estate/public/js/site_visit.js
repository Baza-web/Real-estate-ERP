frappe.ui.form.on("Site Visit", {
	lead_source(frm) {
		if (!frm.doc.lead_source) {
			return;
		}
		frappe.call({
			method: "prime_estate.services.lead_routing.resolve_agent",
			args: { lead_source: frm.doc.lead_source },
			callback: (r) => {
				if (r.message) {
					frm.set_value("hosted_by", r.message);
				}
			},
		});
	},
});
