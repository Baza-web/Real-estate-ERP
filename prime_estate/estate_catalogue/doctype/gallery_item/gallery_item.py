# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import os

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime, today

from prime_estate.services.media import enqueue_processing

APPROVER_ROLES = {"Estate Catalogue Manager", "System Manager"}


class GalleryItem(Document):
	def validate(self):
		self.validate_links()
		self.validate_media()
		self.set_title()
		self.validate_status_change()
		self.validate_rights()
		self.rights_expired = int(bool(self.rights_expiry and getdate(self.rights_expiry) < getdate(today())))

	def after_insert(self):
		if self.file:
			enqueue_processing(self.name)

	def on_update(self):
		if self.flags.in_insert or self.flags.skip_media_processing:
			return
		before = self.get_doc_before_save()
		if not before:
			return
		file_changed = before.file != self.file
		visibility_changed = any(
			bool(before.get(f)) != bool(self.get(f)) for f in ("use_website", "use_social", "use_ads")
		)
		if self.file and (file_changed or visibility_changed):
			self.db_set("processing_status", "Pending", update_modified=False)
			enqueue_processing(self.name)

	# ------------------------------------------------------------------ validations
	def validate_links(self):
		if self.product:
			product_project = frappe.db.get_value("Project Product", self.product, "project")
			if product_project != self.project:
				frappe.throw(_("Product {0} is not part of project {1}.").format(self.product, self.project))
		if self.unit:
			unit = frappe.db.get_value("Property Unit", self.unit, ["project", "product"], as_dict=True)
			if unit and unit.project != self.project:
				frappe.throw(_("Unit {0} is not part of project {1}.").format(self.unit, self.project))
			if unit and not self.product:
				self.product = unit.product

	def validate_media(self):
		if not self.file and not self.video_url:
			frappe.throw(_("Attach a file or add a video URL."))

	def set_title(self):
		if not self.title:
			base = os.path.basename((self.file or self.video_url or "").split("?")[0])
			self.title = (
				os.path.splitext(base)[0].replace("-", " ").replace("_", " ").strip()[:120] or self.media_type
			)

	def validate_status_change(self):
		before = self.get_doc_before_save()
		old_status = before.status if before else "Uploaded"
		if self.status == old_status:
			return
		if self.status in ("Approved", "Archived") or old_status in ("Approved", "Archived"):
			if not (APPROVER_ROLES & set(frappe.get_roles())):
				frappe.throw(
					_("Only an Estate Catalogue Manager can approve or archive gallery media."),
					frappe.PermissionError,
				)
		if self.status == "Approved":
			self.approved_by = frappe.session.user
			self.approved_on = now_datetime()
		elif old_status == "Approved":
			self.approved_by = None
			self.approved_on = None

	def validate_rights(self):
		if self.people_present and (self.use_social or self.use_ads) and not self.consent_obtained:
			frappe.msgprint(
				_(
					"People appear in this image without recorded consent. It won't be offered for Social or Ads until consent is recorded."
				),
				indicator="orange",
				alert=True,
			)
		if self.consent_obtained and not (self.consent_customer or self.consent_document):
			frappe.throw(_("Record who gave consent (customer) or attach the consent document."))
		if self.media_type == "Render" and not self.artists_impression:
			self.artists_impression = 1
