frappe.query_reports["Sales Target vs Actual"] = {
	filters: [
		{
			fieldname: "sales_executive",
			label: __("Sales Executive"),
			fieldtype: "Link",
			options: "User",
		},
		{
			fieldname: "period",
			label: __("Period"),
			fieldtype: "Data",
			description: __("Format: YYYY-MM"),
		},
		{
			fieldname: "development_project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Development Project",
		},
	],
};
