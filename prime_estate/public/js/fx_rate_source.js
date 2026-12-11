frappe.ui.form.on("FX Rate Source", {
	refresh(frm) {
		frm.add_custom_button(__("Refresh Rates Now"), () => {
			frappe.call({
				method: "prime_estate.services.fx.refresh_rates",
				freeze: true,
				freeze_message: __("Fetching live rates..."),
				callback: (r) => {
					const result = r.message || {};
					const updated = result.updated || [];
					const skipped = result.skipped || [];
					let msg = updated.length
						? __("Updated today's rate for: {0}.", [updated.join(", ")])
						: __("No rates were updated.");
					if (skipped.length) {
						msg += " " + __("No live rate available for: {0}.", [skipped.join(", ")]);
					}
					frappe.msgprint(msg);
					frm.reload_doc();
				},
			});
		});
	},
});
