import frappe
from frappe.model.document import Document

ARTISTS_IMPRESSION_DISCLAIMER = "Images are artist's impressions."


class GalleryItem(Document):
	def validate(self):
		if self.people_present and (self.rights_social or self.rights_ads) and not self.consent_reference:
			frappe.throw(
				"Images of people can't be cleared for Social or Ads without a model/customer"
				" consent reference."
			)

	def after_insert(self):
		self.queue_processing()

	def on_update(self):
		if self.has_value_changed("image"):
			self.queue_processing()

	def queue_processing(self):
		frappe.enqueue(
			"prime_estate.utils.image_processing.process_gallery_item",
			queue="short",
			gallery_item=self.name,
		)

	def get_disclaimer(self):
		return ARTISTS_IMPRESSION_DISCLAIMER if self.is_artists_impression else None
