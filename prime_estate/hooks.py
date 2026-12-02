app_name = "prime_estate"
app_title = "Prime Estate"
app_publisher = "BAZA Group"
app_description = "Real estate developer ERP: projects, products, gallery, sales, 3D explorer, creative hub"
app_email = "dev@baza-boutique.com"
app_license = "proprietary"

required_apps = ["frappe/erpnext"]

add_to_apps_screen = [
	{
		"name": "prime_estate",
		"logo": "/assets/prime_estate/images/logo.svg",
		"title": "Prime Estate",
		"route": "/app/estate-catalogue",
	}
]

after_install = "prime_estate.setup.install.after_install"
after_migrate = "prime_estate.setup.install.after_migrate"

doc_events = {
	"Property Unit": {
		"on_update": "prime_estate.services.pricing.on_unit_change",
		"on_trash": "prime_estate.services.pricing.on_unit_trash",
		"after_rename": "prime_estate.services.pricing.on_unit_change",
	},
	"Project Product": {
		"on_trash": "prime_estate.services.pricing.on_product_trash",
	},
}

scheduler_events = {
	"daily": [
		"prime_estate.services.media.flag_expired_rights",
	],
	"cron": {
		"*/5 * * * *": ["prime_estate.services.unit_status.expire_holds"],
	},
}

website_route_rules = [
	{"from_route": "/explore/<slug>", "to_route": "explore"},
]
