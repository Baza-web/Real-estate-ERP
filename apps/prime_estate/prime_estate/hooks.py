app_name = "prime_estate"
app_title = "Prime Estate"
app_publisher = "Baza Web"
app_description = "ERP for a Sri Lankan real estate developer, built on ERPNext v16"
app_email = "dev@baza-boutique.com"
app_license = "Proprietary"
app_version = "0.1.0"

required_apps = ["frappe/erpnext"]

# Phase 0 touches no core doctypes, so there are no doc_events yet.
# Reserved for Phase 1+ (e.g. Sales Invoice / Payment Entry hooks for instalments).
doc_events = {}

# No scheduled jobs in Phase 0. Phase 2 adds unit-hold auto-expiry and payment
# reminders here.
scheduler_events = {}

website_route_rules = [
	{"from_route": "/projects", "to_route": "projects/index"},
	{"from_route": "/projects/<path:slug>", "to_route": "projects/project"},
]
