app_name = "prime_estate"
app_title = "Reality Flow"
app_publisher = "Reality Flow"
app_description = "Reality Flow real-estate ERP: land, housing and apartment sales on instalment plans for a Sri Lankan developer."
app_email = "support@realityflow.lk"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "prime_estate",
# 		"logo": "/assets/prime_estate/logo.png",
# 		"title": "Reality Flow",
# 		"route": "/prime_estate",
# 		"has_permission": "prime_estate.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `prime_estate/dock/prime_estate/prime_estate.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# Phase 9d: shared desk-only CSS (Property Unit media grid, Sale Contract
# higher-stakes button styling) -- kept separate from prime_estate.css,
# which is the public/portal site's own theme.
app_include_css = "/assets/prime_estate/css/desk.css"
# app_include_js = "/assets/prime_estate/js/prime_estate.js"

# include js, css files in header of web template
# web_include_css = "/assets/prime_estate/css/prime_estate.css"
# web_include_js = "/assets/prime_estate/js/prime_estate.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "prime_estate/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Buyer portal: "Grant Portal Access" button on the Sales Order desk form.
# Phase 2a: price list/quote workflow buttons and the bulk re-price action.
doctype_js = {
	"Sales Order": "public/js/sales_order.js",
	"Unit Price List": "public/js/unit_price_list.js",
	"Unit Price Quote": "public/js/unit_price_quote.js",
	"Development Project": "public/js/development_project.js",
	"Payment Plan Template": "public/js/payment_plan_template.js",
	"Unit Booking": "public/js/unit_booking.js",
	"Sale Contract": "public/js/sale_contract.js",
	"Site Visit": "public/js/site_visit.js",
	"FX Rate Source": "public/js/fx_rate_source.js",
	"Property Unit": "public/js/property_unit.js",
	"Commission Entry": "public/js/commission_entry.js",
}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "prime_estate/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Website routes
# --------------
# /projects/<slug> and /explore/<slug> are dynamic, so they are resolved via
# website_route_rules into plain www pages that read frappe.form_dict.slug.

website_route_rules = [
	{"from_route": "/projects/<slug>", "to_route": "projects/project"},
	{"from_route": "/explore/<slug>", "to_route": "explore/explore"},
	{"from_route": "/orders/<name>", "to_route": "orders/order"},
]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Fixtures
# --------
# "Developer accounts" (Section 2): a Company Type Custom Field on ERPNext's
# Company, shipped as a fixture rather than a patch so every site that
# installs this app gets it on migrate, the same as any other fixture.
fixtures = [
	# A single "Custom Field" fixture entry, not one per doctype/field: bench
	# export-fixtures writes the whole custom_field.json fresh from whichever
	# entry it processes last, so two entries both named "Custom Field" would
	# silently clobber each other's export instead of merging.
	{
		"doctype": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					"Company-company_type",
					"Company-contract_liability_account",
					"Company-invoice_lead_days",
					"Sales Invoice-sale_contract",
					"Account-is_construction_cost",
					"Company-revenue_account",
					"Company-cost_of_sales_account",
					"Company-construction_wip_account",
					"Company-contract_asset_account",
					"Company-default_forfeiture_percentage",
					"Company-forfeited_income_account",
				],
			],
		],
	},
	# All 8 module Workspaces + the "Reality Flow" hub, so a fresh site gets the
	# same desk navigation instead of Frappe's bare auto-generated module list.
	{
		"doctype": "Workspace",
		"filters": [
			[
				"name",
				"in",
				[
					"Reality Flow",
					"Project Catalogue",
					"Project Gallery",
					"Development",
					"Pricing",
					"Sales Pipeline",
					"Revenue",
					"Construction",
					"Sri Lanka",
					"Procurement",
					"Finance & Accounts",
					"Reports & Admin",
					"People",
				],
			],
		],
	},
]

# NOTE: Sales Order.property_unit (used by services.portal, below) is NOT a
# fixture here. It already exists -- Phase 1's "Property Unit" Accounting
# Dimension (patches/v1_0/create_accounting_dimensions.py) makes ERPNext's
# own accounting_dimension machinery auto-generate that exact Link field on
# Sales Order (and every other dimension-enabled transaction doctype). A
# second, app-owned fixture for the same fieldname would fight that
# machinery instead of reusing it.

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "prime_estate.utils.jinja_methods",
# 	"filters": "prime_estate.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "prime_estate.install.before_install"
# after_install = "prime_estate.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "prime_estate.uninstall.before_uninstall"
# after_uninstall = "prime_estate.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "prime_estate.utils.before_app_install"
# after_app_install = "prime_estate.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "prime_estate.utils.before_app_uninstall"
# after_app_uninstall = "prime_estate.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "prime_estate.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "prime_estate.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "prime_estate.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["prime_estate.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Buyer portal (see docs/BUYER_PORTAL_PLAN.md): reject a Sales Order that
# would double-sell a Property Unit already committed on another
# non-cancelled order. Doesn't touch Property Unit.status -- that stays
# governed exclusively by services.unit_status.transition().
#
# Phase 2d: keep Sale Contract Payment Schedule.paid_amount/outstanding in
# sync with whatever a Payment Entry actually reconciled (ours or a manual
# one), and free a schedule row for re-invoicing if its Sales Invoice is
# ever cancelled directly.
doc_events = {
	"Sales Order": {
		"validate": "prime_estate.services.portal.validate_sales_order",
	},
	"Payment Entry": {
		"on_submit": "prime_estate.services.invoicing.sync_payment_entry_references",
		"on_cancel": "prime_estate.services.invoicing.sync_payment_entry_references",
	},
	"Sales Invoice": {
		"on_cancel": "prime_estate.services.invoicing.clear_schedule_row_on_invoice_cancel",
	},
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"prime_estate.tasks.all"
# 	],
# 	"daily": [
# 		"prime_estate.tasks.daily"
# 	],
# 	"hourly": [
# 		"prime_estate.tasks.hourly"
# 	],
# 	"weekly": [
# 		"prime_estate.tasks.weekly"
# 	],
# 	"monthly": [
# 		"prime_estate.tasks.monthly"
# 	],
# }

scheduler_events = {
	"cron": {
		# Section 4.2: release any Held unit whose hold has expired.
		"*/5 * * * *": [
			"prime_estate.services.unit_status.expire_holds",
		],
	},
	"daily": [
		# Phase 2d (4.4.2): raise Sales Invoices for Sale Contract Payment
		# Schedule rows coming due. Construction-milestone-linked plans are
		# skipped (Construction Milestone is Phase 5), not silently dropped --
		# see services/invoicing.py's own docstring.
		"prime_estate.services.invoicing.generate_due_invoices",
		# Phase 2e (4.4.5): T-7/T-1/Due/T+7/T+30 payment reminders. Email and
		# in-app only this phase -- see services/reminders.py's own docstring
		# for why WhatsApp/SMS aren't attempted yet.
		"prime_estate.services.reminders.send_due_reminders",
		# Phase 4b: today's LKR<->USD/EUR/GBP/AUD rates for the Project
		# Dashboard's currency switcher -- see services/fx.py's own docstring.
		"prime_estate.services.fx.refresh_rates",
	],
}

# Testing
# -------

# before_tests = "prime_estate.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "prime_estate.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "prime_estate.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "prime_estate.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["prime_estate.utils.before_request"]
# after_request = ["prime_estate.utils.after_request"]

# Job Events
# ----------
# before_job = ["prime_estate.utils.before_job"]
# after_job = ["prime_estate.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"prime_estate.auth.validate"
# ]

# on_social_login = "prime_estate.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
