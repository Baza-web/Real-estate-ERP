frappe.query_reports["Commission Ledger"] = {
	filters: [
		{
			fieldname: "channel_partner",
			label: __("Channel Partner"),
			fieldtype: "Link",
			options: "Channel Partner",
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nPending\nApproved\nPaid\nVoid",
		},
	],
};
