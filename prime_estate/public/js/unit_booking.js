frappe.ui.form.on("Unit Booking", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		const reload = () => frm.reload_doc();

		if (frm.doc.status === "Draft") {
			frm.add_custom_button(__("Submit for KYC"), () => {
				frappe.call({
					method: "prime_estate.services.booking.submit_for_kyc",
					args: { booking: frm.doc.name },
					freeze: true,
					callback: reload,
				});
			});
		}

		if (!frm.doc.booking_fee_payment_entry && frm.doc.status !== "Cancelled") {
			frm.add_custom_button(__("Record Booking Fee"), () => {
				const dialog = new frappe.ui.Dialog({
					title: __("Record Booking Fee"),
					fields: [
						{ fieldname: "mode_of_payment", fieldtype: "Link", options: "Mode of Payment", label: __("Mode of Payment"), default: frm.doc.mode_of_payment },
						{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference No") },
						{ fieldname: "reference_date", fieldtype: "Date", label: __("Reference Date"), default: frappe.datetime.get_today() },
					],
					primary_action_label: __("Record"),
					primary_action: (values) => {
						frappe.call({
							method: "prime_estate.services.booking.record_booking_fee",
							args: { booking: frm.doc.name, ...values },
							freeze: true,
							callback: () => {
								dialog.hide();
								reload();
							},
						});
					},
				});
				dialog.show();
			});
		}

		if (frm.doc.status === "KYC Pending" && frm.doc.kyc_verified && frm.doc.booking_fee_payment_entry) {
			frm.add_custom_button(__("Confirm Booking"), () => {
				frappe.call({
					method: "prime_estate.services.booking.confirm_booking",
					args: { booking: frm.doc.name },
					freeze: true,
					callback: reload,
				});
			});
		}

		if (["Draft", "KYC Pending", "Booked"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Cancel Booking"), () => {
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason (optional)") },
					(values) => {
						frappe.call({
							method: "prime_estate.services.booking.cancel_booking",
							args: { booking: frm.doc.name, reason: values.reason },
							freeze: true,
							callback: reload,
						});
					},
					__("Cancel Booking")
				);
			});
		}
	},
});
