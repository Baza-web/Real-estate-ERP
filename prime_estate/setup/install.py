"""Install / migrate hooks: roles and default settings."""

import frappe

ROLES = {
	"Estate Catalogue Manager": "Approves gallery media and edits project & product facts.",
	"Creative": "Plans content. Reads the catalogue and uploads media; cannot approve or see cost data.",
}


def after_install():
	ensure_roles()
	ensure_settings()


def after_migrate():
	ensure_roles()


def ensure_roles():
	for role_name, description in ROLES.items():
		if frappe.db.exists("Role", role_name):
			continue
		frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": role_name,
				"desk_access": 1,
				"description": description,
			}
		).insert(ignore_permissions=True)


def ensure_settings():
	settings = frappe.get_single("Catalogue Settings")
	if not settings.artists_impression_disclaimer:
		settings.artists_impression_disclaimer = (
			"Images are artist's impressions and for illustration purposes only."
		)
	settings.min_ad_width = settings.min_ad_width or 1080
	settings.min_ad_height = settings.min_ad_height or 1080
	settings.duplicate_hash_threshold = settings.duplicate_hash_threshold or 6
	settings.reuse_warning_count = settings.reuse_warning_count or 3
	settings.reuse_warning_days = settings.reuse_warning_days or 30
	settings.watermark_opacity = settings.watermark_opacity or 60
	settings.save(ignore_permissions=True)
