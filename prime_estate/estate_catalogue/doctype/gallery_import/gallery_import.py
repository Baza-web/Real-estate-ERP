# Copyright (c) 2026, BAZA Group and contributors
# For license information, please see license.txt

import os
import zipfile

import frappe
from frappe import _
from frappe.model.document import Document

from prime_estate.services.media import IMAGE_EXTENSIONS

MAX_FILES = 500
MAX_TOTAL_MB = 1024


class GalleryImport(Document):
	def validate(self):
		if not (self.zip_file or "").lower().endswith(".zip"):
			frappe.throw(_("Attach a .zip file."))
		if self.product and frappe.db.get_value("Project Product", self.product, "project") != self.project:
			frappe.throw(_("Product {0} is not part of project {1}.").format(self.product, self.project))

	def on_submit(self):
		self.db_set("import_status", "Queued")
		frappe.enqueue(
			"prime_estate.estate_catalogue.doctype.gallery_import.gallery_import.run_import",
			queue="long",
			import_name=self.name,
			enqueue_after_commit=True,
			now=bool(frappe.flags.in_test),
		)


def run_import(import_name):
	imp = frappe.get_doc("Gallery Import", import_name)
	imp.db_set("import_status", "Processing")
	log, created = [], 0
	try:
		file_name = frappe.db.get_value("File", {"file_url": imp.zip_file}, "name")
		path = frappe.get_doc("File", file_name).get_full_path()
		with zipfile.ZipFile(path) as zf:
			members = [m for m in zf.infolist() if not m.is_dir() and _is_media(m.filename)]
			if len(members) > MAX_FILES:
				frappe.throw(
					_("ZIP has {0} images; the limit is {1} per import.").format(len(members), MAX_FILES)
				)
			if sum(m.file_size for m in members) > MAX_TOTAL_MB * 1024 * 1024:
				frappe.throw(_("ZIP is larger than {0} MB uncompressed.").format(MAX_TOTAL_MB))
			for m in members:
				base = os.path.basename(m.filename)
				try:
					content = zf.read(m)
					f = frappe.get_doc(
						{
							"doctype": "File",
							"file_name": base,
							"content": content,
							"is_private": 0 if (imp.use_website or imp.use_social or imp.use_ads) else 1,
						}
					)
					f.flags.ignore_permissions = True
					f.insert()
					item = frappe.get_doc(
						{
							"doctype": "Gallery Item",
							"project": imp.project,
							"product": imp.product,
							"media_type": imp.media_type,
							"source": imp.source,
							"file": f.file_url,
							"use_internal": 1,
							"use_website": imp.use_website,
							"use_social": imp.use_social,
							"use_ads": imp.use_ads,
							"artists_impression": imp.artists_impression,
							"uploaded_via": "ZIP Import",
						}
					)
					item.flags.ignore_permissions = True
					item.insert()
					f.db_set({"attached_to_doctype": "Gallery Item", "attached_to_name": item.name})
					created += 1
				except Exception as e:
					log.append(f"{base}: {e}")
		imp.db_set(
			{"import_status": "Completed", "items_created": created, "import_log": "\n".join(log)[:5000]}
		)
	except Exception as e:
		frappe.db.rollback()
		imp.db_set({"import_status": "Failed", "items_created": created, "import_log": str(e)[:5000]})
		frappe.log_error(title=f"Gallery Import {import_name} failed")


def _is_media(name):
	base = os.path.basename(name)
	if base.startswith(".") or "__MACOSX" in name:
		return False
	return os.path.splitext(base.lower())[1] in IMAGE_EXTENSIONS
