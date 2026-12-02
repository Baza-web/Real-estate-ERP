// Copyright (c) 2026, BAZA Group and contributors
// For license information, please see license.txt

frappe.ui.form.on("Property Unit", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.set_query("floor_ref", () => ({ filters: { building: frm.doc.building } }));
		frm.set_query("building", () => ({ filters: { project: frm.doc.project } }));
		frm.set_query("product", () => ({ filters: { project: frm.doc.project } }));

		frappe.call("prime_estate.api.unit.allowed_actions", { unit: frm.doc.name }).then((r) => {
			for (const a of r.message || []) {
				frm.add_custom_button(__(a.label), () => run_action(frm, a), __("Status"));
			}
		});
		frappe.call("prime_estate.api.unit.history", { unit: frm.doc.name }).then((r) => {
			const rows = (r.message || []).map((l) => `<tr>
				<td>${frappe.datetime.str_to_user(l.logged_at)}</td><td>${frappe.utils.escape_html(l.action)}</td>
				<td>${frappe.utils.escape_html(l.from_status)} → <b>${frappe.utils.escape_html(l.to_status)}</b></td>
				<td>${frappe.utils.escape_html(l.user)}</td><td>${frappe.utils.escape_html(l.reason || "")}</td></tr>`).join("");
			frm.dashboard.clear_headline();
			if (rows) {
				frm.dashboard.add_section(
					`<table class="table table-sm small"><thead><tr><th>${__("When")}</th><th>${__("Action")}</th>
					<th>${__("Status")}</th><th>${__("By")}</th><th>${__("Reason")}</th></tr></thead><tbody>${rows}</tbody></table>`,
					__("Status history")
				);
				frm.dashboard.show();
			}
		});
	},
});

function run_action(frm, a) {
	const fields = [{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: a.needs_reason ? 1 : 0 }];
	if (a.action === "hold") {
		fields.unshift({ fieldname: "held_for", fieldtype: "Data", label: __("Held for (customer or lead)") });
	}
	frappe.prompt(fields, (values) => {
		frappe.call({
			method: "prime_estate.api.unit.act",
			args: { unit: frm.doc.name, action: a.action, ...values },
			freeze: true,
		}).then(() => frm.reload_doc());
	}, __(a.label), __("Confirm"));
}
