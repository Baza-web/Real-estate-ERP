frappe.ui.form.on("Development Project", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frm.add_custom_button(__("Bulk Re-price (Preview)"), () => {
			frappe.call({
				method: "prime_estate.services.pricing.bulk_reprice",
				args: { project: frm.doc.name, apply: false },
				freeze: true,
				callback: (r) => {
					const rows = r.message || [];
					if (!rows.length) {
						frappe.msgprint(__("No active units to re-price, or no Active Unit Price List for this project."));
						return;
					}
					const body = rows
						.map(
							(row) =>
								`<tr><td>${row.unit}</td><td>${format_currency(row.old_price, "LKR")}</td><td>${format_currency(row.new_price, "LKR")}</td></tr>`
						)
						.join("");
					const dialog = new frappe.ui.Dialog({
						title: __("Re-price Preview: {0}", [frm.doc.name]),
						fields: [
							{
								fieldtype: "HTML",
								options: `<table class="table table-bordered"><thead><tr><th>${__("Unit")}</th><th>${__("Old Price")}</th><th>${__("New Price")}</th></tr></thead><tbody>${body}</tbody></table>`,
							},
						],
						primary_action_label: __("Apply to all {0} units", [rows.length]),
						primary_action: () => {
							frappe.call({
								method: "prime_estate.services.pricing.bulk_reprice",
								args: { project: frm.doc.name, apply: true },
								freeze: true,
								callback: () => {
									dialog.hide();
									frappe.msgprint(__("Re-priced {0} units.", [rows.length]));
								},
							});
						},
					});
					dialog.show();
				},
			});
		});
	},
});
