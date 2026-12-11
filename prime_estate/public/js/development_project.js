frappe.ui.form.on("Development Project", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frm.add_custom_button(__("View Dashboard"), () => {
			frappe.route_options = { project: frm.doc.name };
			frappe.set_route("project-dashboard");
		});
		frm.add_custom_button(__("Manage Sales Access"), () => {
			frappe.call({
				method: "prime_estate.services.sales_access.list_grants",
				freeze: true,
				callback: (r) => {
					const grants = (r.message || []).filter((g) => g.project === frm.doc.name);
					const dialog = new frappe.ui.Dialog({
						title: __("Sales Access: {0}", [frm.doc.name]),
						fields: [
							{
								fieldtype: "HTML",
								fieldname: "current",
								options: grants.length
									? `<p>${__("Already granted to")}: ${grants.map((g) => frappe.utils.escape_html(g.user)).join(", ")}</p>`
									: `<p>${__("No Sales Executive has access to this project yet.")}</p>`,
							},
							{
								fieldtype: "Link",
								fieldname: "user",
								label: __("Sales Executive"),
								options: "User",
								reqd: 1,
							},
						],
						primary_action_label: __("Grant Access"),
						primary_action: ({ user }) => {
							frappe.call({
								method: "prime_estate.services.sales_access.grant",
								args: { user: user, projects: [frm.doc.name] },
								freeze: true,
								callback: (res) => {
									dialog.hide();
									const already = (res.message || {}).already_granted || [];
									frappe.msgprint(
										already.length
											? __("{0} already had access.", [user])
											: __("Granted {0} access to {1}.", [user, frm.doc.name])
									);
								},
							});
						},
						secondary_action_label: __("Revoke Access"),
						secondary_action: ({ user }) => {
							frappe.call({
								method: "prime_estate.services.sales_access.revoke",
								args: { user: user, projects: [frm.doc.name] },
								freeze: true,
								callback: () => {
									dialog.hide();
									frappe.msgprint(__("Revoked {0}'s access to {1}.", [user, frm.doc.name]));
								},
							});
						},
					});
					dialog.show();
				},
			});
		});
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
