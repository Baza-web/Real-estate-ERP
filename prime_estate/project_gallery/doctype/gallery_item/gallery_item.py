import frappe
from frappe.model.document import Document


class GalleryItem(Document):
	def validate(self):
		if self.has_people and not self.consent:
			frappe.msgprint(
				frappe._(
					"This item is marked as having people but has no consent record. "
					"It will be hidden from the Social/Ads picker until one is added."
				),
				indicator="orange",
				alert=True,
			)

	def after_insert(self):
		if self.image:
			frappe.enqueue(
				"prime_estate.services.media.process_gallery_item",
				queue="short",
				gallery_item=self.name,
			)
