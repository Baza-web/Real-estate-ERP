from frappe.model.document import Document

from prime_estate.services import construction


class RetentionRelease(Document):
	def validate(self):
		construction.validate_retention_release(self)

	def on_submit(self):
		construction.post_retention_release(self)

	def on_cancel(self):
		construction.unpost_retention_release(self)
