const CURRENCIES = ["LKR", "USD", "EUR", "GBP", "AUD"];

frappe.pages["group-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Group Dashboard"),
		single_column: true,
	});

	wrapper.dashboard = new prime_estate.GroupDashboard(page);
};

prime_estate = window.prime_estate || {};

prime_estate.GroupDashboard = class GroupDashboard {
	constructor(page) {
		this.page = page;
		this.currency = "LKR";
		this.setup_controls();
		// page.body/page.main is the same element page_form is prepended to --
		// rendering straight into it would wipe the currency field on every
		// refresh, so everything below mounts into its own child (same
		// gotcha as project_dashboard.js, documented in CLAUDE.md).
		this.$content = $('<div class="pe-dashboard-content"></div>').appendTo(this.page.body);
		this.refresh();
	}

	setup_controls() {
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

	format_value(value) {
		if (value === null || value === undefined) {
			return __("No rate yet");
		}
		return format_currency(value, this.currency);
	}

	refresh() {
		frappe.call({
			method: "prime_estate.project_catalogue.page.group_dashboard.group_dashboard.get_summary",
			args: { currency: this.currency },
			freeze: true,
			callback: (r) => {
				if (r.message) {
					this.render(r.message);
				}
			},
		});
	}

	render(summary) {
		const rate_warning = summary.rate_unavailable
			? `<div class="alert alert-warning">${__("No live rate has been fetched for {0} yet -- refresh it from an FX Rate Source record.", [summary.currency])}</div>`
			: "";

		this.$content.html(`
			<div class="pe-group-dashboard">
				${rate_warning}
				<div class="row">${this.render_kpi_cards(summary)}</div>
				<div class="row" style="margin-top: 10px;">
					<div class="col-sm-7">
						<div class="pe-dashboard-card">
							<div class="pe-dashboard-card-label">${__("Revenue vs Construction Spend")}</div>
							<div class="pe-chart"></div>
						</div>
					</div>
					<div class="col-sm-5">
						<div class="pe-dashboard-card">
							<div class="pe-dashboard-card-label">${__("Sales Targets -- this month")}</div>
							${this.render_sales_targets(summary.sales_targets)}
						</div>
					</div>
				</div>
				<div class="row" style="margin-top: 10px;">
					<div class="col-sm-12">
						<div class="pe-dashboard-card">
							<div class="pe-dashboard-card-label">${__("Recent Activity")}</div>
							${this.render_activity(summary.recent_activity)}
						</div>
					</div>
				</div>
			</div>
		`);

		this.render_chart(summary.by_month);
	}

	render_kpi_cards(summary) {
		const units = summary.units_sold;
		const cards = [
			{
				label: __("Units Sold"),
				value: `${units.sold} / ${units.total}`,
				color: "#006685",
			},
			{
				label: __("Revenue Recognised YTD"),
				value: this.format_value(summary.revenue_recognised_ytd),
				color: "#00AD65",
			},
			{
				label: __("Construction Spend vs Budget"),
				value: `${this.format_value(summary.construction_spend)} / ${this.format_value(summary.construction_budget)}`,
				color: "#F09C00",
			},
			{
				label: __("Commission Payable Outstanding"),
				value: this.format_value(summary.commission_payable_outstanding),
				color: "#E24C4C",
			},
		];

		return cards
			.map(
				(card) => `
					<div class="col-sm-3">
						<div class="pe-dashboard-card" style="border-top: 3px solid ${card.color};">
							<div class="pe-dashboard-card-label">${card.label}</div>
							<div class="pe-dashboard-card-count" style="font-size: 20px;">${card.value}</div>
						</div>
					</div>`
			)
			.join("");
	}

	render_chart(by_month) {
		const $chart = this.$content.find(".pe-chart");
		if (!by_month.length || !$chart.length) {
			return;
		}
		new frappe.Chart($chart[0], {
			type: "bar",
			height: 260,
			colors: ["#00AD65", "#F09C00"],
			data: {
				labels: by_month.map((row) => row.month),
				datasets: [
					{ name: __("Revenue"), values: by_month.map((row) => row.revenue) },
					{ name: __("Construction Spend"), values: by_month.map((row) => row.construction_spend) },
				],
			},
			axisOptions: { xIsSeries: 1 },
		});
	}

	render_sales_targets(targets) {
		if (!targets.length) {
			return `<div class="text-muted" style="padding: 10px 0;">${__("No Sales Targets set for this month yet.")}</div>`;
		}
		return targets
			.map((row) => {
				const pct = row.pct_of_target === null || row.pct_of_target === undefined ? null : Math.round(row.pct_of_target);
				const bar = pct === null ? "" : `
					<div class="progress" style="height: 6px; margin: 4px 0 0;">
						<div class="progress-bar" role="progressbar" style="width: ${Math.min(pct, 100)}%; background: ${pct >= 100 ? "#00AD65" : pct >= 60 ? "#F09C00" : "#E24C4C"};"></div>
					</div>`;
				return `
					<div style="padding: 8px 0; border-bottom: 1px solid var(--border-color, #e9ecef);">
						<div style="display: flex; justify-content: space-between;">
							<span>${frappe.user_info(row.sales_executive).fullname || row.sales_executive}</span>
							<span>${pct === null ? __("No target") : pct + "%"}</span>
						</div>
						${bar}
					</div>`;
			})
			.join("");
	}

	render_activity(rows) {
		if (!rows.length) {
			return `<div class="text-muted" style="padding: 10px 0;">${__("No recent activity yet.")}</div>`;
		}
		const body = rows
			.map(
				(row) => `
					<tr>
						<td>${row.doctype}</td>
						<td><a href="/app/${frappe.router.slug(row.doctype)}/${encodeURIComponent(row.name)}">${row.name}</a></td>
						<td>${row.activity_date ? frappe.datetime.str_to_user(row.activity_date) : ""}</td>
						<td class="text-right">${row.amount === null ? "" : this.format_value(row.amount)}</td>
						<td>${row.status || ""}</td>
					</tr>`
			)
			.join("");
		return `
			<table class="table table-bordered" style="margin-top: 8px;">
				<thead>
					<tr>
						<th>${__("Type")}</th>
						<th>${__("Reference")}</th>
						<th>${__("Date")}</th>
						<th class="text-right">${__("Amount")}</th>
						<th>${__("Status")}</th>
					</tr>
				</thead>
				<tbody>${body}</tbody>
			</table>`;
	}
};
