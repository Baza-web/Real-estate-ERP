frappe.ui.form.on("Payment Plan Template", {
	refresh(frm) {
		const GENERATED_PLAN_TYPES = ["Down-payment + Monthly", "1% Monthly Interest-free"];
		if (frm.is_new() || !GENERATED_PLAN_TYPES.includes(frm.doc.plan_type)) {
			return;
		}

		frm.add_custom_button(__("Generate Schedule"), () => {
			frappe.call({
				method: "prime_estate.sales_pipeline.doctype.payment_plan_template.payment_plan_template.generate_schedule",
				args: { payment_plan_template: frm.doc.name },
				freeze: true,
				callback: () => frm.reload_doc(),
			});
		});
	},
});
