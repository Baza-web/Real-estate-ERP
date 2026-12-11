const CURRENCIES = ["LKR", "USD", "EUR", "GBP", "AUD"];

const GROUP_LABELS = {
	available: { label: __("Available"), color: "#00AD65", statuses: ["Available"] },
	in_progress: { label: __("In Progress"), color: "#F09C00", statuses: ["Held", "Reserved", "Booked"] },
	sold: {
		label: __("Sold"),
		color: "#006685",
		statuses: ["Agreement Signed", "Registered", "Handed Over"],
	},
};

frappe.pages["project-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Project Dashboard"),
		single_column: true,
	});

	wrapper.dashboard = new prime_estate.ProjectDashboard(page);
};

frappe.pages["project-dashboard"].on_page_show = function (wrapper) {
	if (frappe.route_options && frappe.route_options.project && wrapper.dashboard) {
		wrapper.dashboard.project_field.set_value(frappe.route_options.project);
		frappe.route_options = null;
	}
};

prime_estate = window.prime_estate || {};

prime_estate.ProjectDashboard = class ProjectDashboard {
	constructor(page) {
		this.page = page;
		this.currency = "LKR";
		this.setup_controls();
		// page.body/page.main is the same element page_form is prepended to --
		// rendering straight into it would wipe the project/currency fields
		// on every refresh, so everything below mounts into its own child.
		this.$content = $('<div class="pe-dashboard-content"></div>').appendTo(this.page.body);
		this.render_empty();
	}

	setup_controls() {
		this.project_field = this.page.add_field({
			fieldtype: "Link",
			fieldname: "project",
			options: "Development Project",
			label: __("Project"),
			reqd: 1,
			change: () => {
				this.project = this.project_field.get_value();
				this.refresh();
			},
		});

		this.currency_field = this.page.add_field({
			fieldtype: "Select",
			fieldname: "currency",
			options: CURRENCIES.join("\n"),
			label: __("Currency"),
			default: "LKR",
			change: () => {
				this.currency = this.currency_field.get_value() || "LKR";
				this.refresh();
			},
		});
	}

	render_empty() {
		this.$content.html(
			`<div class="text-muted text-center" style="padding: 60px 0;">${__("Select a project to see its dashboard.")}</div>`
		);
	}

	refresh() {
		if (!this.project) {
			this.render_empty();
			return;
		}
		frappe.call({
			method: "prime_estate.project_catalogue.page.project_dashboard.project_dashboard.get_summary",
			args: { project: this.project, currency: this.currency },
			freeze: true,
			callback: (r) => {
				if (r.message) {
					this.render(r.message);
				}
			},
		});
	}

	open_unit_list(statuses) {
		frappe.route_options = {
			project: this.project,
			status: statuses.length > 1 ? ["in", statuses] : statuses[0],
		};
		frappe.set_route("List", "Property Unit");
	}

	format_value(value) {
		if (value === null || value === undefined) {
			return __("No rate yet");
		}
		return format_currency(value, this.currency);
	}

	render(summary) {
		const headline = Object.entries(GROUP_LABELS)
			.map(([key, meta]) => {
				const group = summary[key];
				return `
					<div class="col-sm-4">
						<div class="pe-dashboard-card" data-statuses='${JSON.stringify(meta.statuses)}' style="border-top: 3px solid ${meta.color};">
							<div class="pe-dashboard-card-label">${meta.label}</div>
							<div class="pe-dashboard-card-count">${group.count}</div>
							<div class="pe-dashboard-card-value">${this.format_value(group.value)}</div>
						</div>
					</div>`;
			})
			.join("");

		const rows = summary.statuses
			.map(
				(row) => `
					<tr class="pe-dashboard-row" data-statuses='${JSON.stringify([row.status])}'>
						<td>${row.status}</td>
						<td class="text-right">${row.count}</td>
						<td class="text-right">${this.format_value(row.value)}</td>
					</tr>`
			)
			.join("");

		const rate_warning = summary.rate_unavailable
			? `<div class="alert alert-warning">${__("No live rate has been fetched for {0} yet -- refresh it from an FX Rate Source record.", [summary.currency])}</div>`
			: "";

		this.$content.html(`
			<div class="pe-dashboard">
				${rate_warning}
				<div class="row">${headline}</div>
				<table class="table table-bordered" style="margin-top: 20px;">
					<thead><tr><th>${__("Status")}</th><th class="text-right">${__("Units")}</th><th class="text-right">${__("Value")}</th></tr></thead>
					<tbody>${rows}</tbody>
				</table>
			</div>
		`);

		this.$content
			.find(".pe-dashboard-card, .pe-dashboard-row")
			.css("cursor", "pointer")
			.on("click", (e) => {
				const statuses = JSON.parse($(e.currentTarget).attr("data-statuses"));
				this.open_unit_list(statuses);
			});
	}
};
