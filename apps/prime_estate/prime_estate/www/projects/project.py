import frappe

from prime_estate.api.gallery import get_eligible_media


def get_context(context):
	slug = frappe.local.form_dict.get("slug") or frappe.request.path.rsplit("/", 1)[-1]
	project = frappe.get_all(
		"Development Project", filters={"slug": slug, "published": 1}, limit=1
	)
	if not project:
		raise frappe.PageDoesNotExistError

	context.no_cache = 1
	context.project = frappe.get_doc("Development Project", project[0].name)
	context.products = frappe.get_all(
		"Project Product",
		filters={"project": project[0].name},
		fields=["name", "product_name", "category", "price_from", "price_to", "available_units", "total_units"],
	)
	context.hero_media = get_eligible_media(project=project[0].name, channel="Website")
	return context
