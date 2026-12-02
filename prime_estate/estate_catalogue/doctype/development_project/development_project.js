// Copyright (c) 2026, BAZA Group and contributors
// For license information, please see license.txt

frappe.ui.form.on("Development Project", {
	refresh(frm) {
		if (frm.is_new() || !frm.doc.route) return;
		const slug = frm.doc.route.split("/").pop();
		frm.add_custom_button(__("3D Explorer"), () => window.open(`/explore/${slug}`), __("View"));
		frm.add_custom_button(__("Website page"), () => window.open(`/${frm.doc.route}`), __("View"));
	},
});
