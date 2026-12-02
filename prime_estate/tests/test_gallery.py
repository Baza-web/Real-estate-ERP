"""Gallery: processing, duplicates, approval rules, picker filters, disclaimer, usage, ZIP import."""

import io
import zipfile

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from prime_estate.services.picker import get_pickable_media, record_usage, rejection_reason
from prime_estate.tests.utils import image_bytes, make_file, make_gallery_item, make_project, make_user

PROJECT = "_Test Gallery Project"


class TestGalleryProcessing(IntegrationTestCase):
	def setUp(self):
		make_project(PROJECT)

	def test_crops_and_metadata_generated(self):
		item = make_gallery_item(PROJECT, seed=11, size=(1600, 1200))
		self.assertEqual(item.processing_status, "Done")
		self.assertEqual((item.width, item.height, item.orientation), (1600, 1200, "Landscape"))
		self.assertEqual(len(item.dhash), 16)
		renditions = {r.rendition: (r.width, r.height) for r in item.renditions}
		for label, (rw, rh) in {"1:1": (1, 1), "4:5": (4, 5), "9:16": (9, 16), "16:9": (16, 9)}.items():
			self.assertIn(label, renditions)
			w, h = renditions[label]
			self.assertAlmostEqual(w / h, rw / rh, delta=0.01, msg=label)
		self.assertIn("Web", renditions)
		self.assertIn("Thumbnail", renditions)
		self.assertFalse(item.low_resolution)

	def test_renditions_have_no_exif(self):
		from PIL import Image

		item = make_gallery_item(PROJECT, seed=12)
		url = next(r.file_url for r in item.renditions if r.rendition == "Web")
		content = frappe.get_doc("File", {"file_url": url}).get_content()
		with Image.open(io.BytesIO(content)) as img:
			self.assertEqual(len(img.getexif()), 0)

	def test_duplicate_detected(self):
		original = make_gallery_item(PROJECT, seed=21)
		copy = make_gallery_item(PROJECT, seed=21, shrink=True)  # same picture, resized and re-saved
		self.assertEqual(copy.duplicate_of, original.name)
		different = make_gallery_item(PROJECT, seed=22)
		self.assertFalse(different.duplicate_of)

	def test_low_resolution_flagged(self):
		item = make_gallery_item(PROJECT, seed=31, size=(800, 600))
		self.assertTrue(item.low_resolution)

	def test_render_is_always_artists_impression(self):
		item = make_gallery_item(PROJECT, seed=41, media_type="Render", source="Architect Render")
		self.assertTrue(item.artists_impression)


class TestGalleryApproval(IntegrationTestCase):
	def setUp(self):
		make_project(PROJECT)
		self.creative = make_user("_test_creative@example.com", ["Creative"])
		self.manager = make_user("_test_catalogue_mgr@example.com", ["Estate Catalogue Manager"])

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_creative_cannot_approve(self):
		item = make_gallery_item(PROJECT, status="Uploaded", seed=51)
		frappe.set_user(self.creative)
		doc = frappe.get_doc("Gallery Item", item.name)
		doc.status = "Approved"
		with self.assertRaises(frappe.PermissionError):
			doc.save()

	def test_manager_can_approve_and_is_recorded(self):
		item = make_gallery_item(PROJECT, status="Uploaded", seed=52)
		frappe.set_user(self.manager)
		doc = frappe.get_doc("Gallery Item", item.name)
		doc.status = "Approved"
		doc.save()
		self.assertEqual(doc.approved_by, self.manager)
		self.assertTrue(doc.approved_on)

	def test_creative_cannot_edit_project_facts(self):
		frappe.set_user(self.creative)
		self.assertFalse(frappe.has_permission("Development Project", "write"))
		self.assertTrue(frappe.has_permission("Development Project", "read"))
		self.assertTrue(frappe.has_permission("Gallery Item", "create"))

	def test_consent_needs_a_record(self):
		with self.assertRaises(frappe.ValidationError):
			make_gallery_item(PROJECT, seed=53, people_present=1, consent_obtained=1)


class TestMediaPicker(IntegrationTestCase):
	def setUp(self):
		make_project(PROJECT)

	def picked(self, channel):
		return {m.name for m in get_pickable_media(PROJECT, channel)}

	def test_picker_filters(self):
		ok = make_gallery_item(PROJECT, seed=61, use_website=1, use_social=1, use_ads=1)
		unapproved = make_gallery_item(PROJECT, status="Uploaded", seed=62, use_website=1, use_social=1)
		archived = make_gallery_item(PROJECT, status="Archived", seed=63, use_website=1)
		expired = make_gallery_item(
			PROJECT, seed=64, use_website=1, use_social=1, rights_expiry=add_days(today(), -1)
		)
		website_only = make_gallery_item(PROJECT, seed=65, use_website=1)
		no_consent = make_gallery_item(PROJECT, seed=66, use_website=1, use_social=1, people_present=1)
		consented = make_gallery_item(
			PROJECT,
			seed=67,
			use_social=1,
			people_present=1,
			consent_obtained=1,
			consent_document=make_file(image_bytes(1), "consent.jpg", private=1),
		)
		small = make_gallery_item(PROJECT, seed=68, size=(700, 500), use_ads=1, use_social=1)

		social = self.picked("Social")
		self.assertIn(ok.name, social)
		self.assertIn(consented.name, social)
		self.assertIn(small.name, social)
		for hidden in (unapproved, archived, expired, website_only, no_consent):
			self.assertNotIn(hidden.name, social, hidden.name)

		ads = self.picked("Ads")
		self.assertIn(ok.name, ads)
		self.assertNotIn(small.name, ads)  # too small for ads
		self.assertEqual(
			rejection_reason(frappe.get_doc("Gallery Item", small.name), "Ads"), "Resolution too low for Ads"
		)

		website = self.picked("Website")
		self.assertIn(website_only.name, website)
		self.assertNotIn(no_consent.name, website)

	def test_artists_impression_carries_disclaimer(self):
		render = make_gallery_item(
			PROJECT, seed=71, media_type="Render", source="Architect Render", use_website=1
		)
		photo = make_gallery_item(PROJECT, seed=72, use_website=1)
		media = {m.name: m for m in get_pickable_media(PROJECT, "Website")}
		self.assertTrue(media[render.name].disclaimer)
		self.assertIsNone(media[photo.name].disclaimer)

	def test_usage_tracking_and_reuse_warning(self):
		item = make_gallery_item(PROJECT, seed=81, use_social=1)
		for _ in range(3):
			record_usage(item.name, "Social", notes="test post")
		self.assertEqual(frappe.db.get_value("Gallery Item", item.name, "usage_count"), 3)
		media = {m.name: m for m in get_pickable_media(PROJECT, "Social")}
		self.assertTrue(media[item.name].reuse_warning)

	def test_cannot_record_usage_on_unlicensed_channel(self):
		item = make_gallery_item(PROJECT, seed=82, use_website=1)
		with self.assertRaises(frappe.ValidationError):
			record_usage(item.name, "Ads")


class TestGalleryImport(IntegrationTestCase):
	def test_zip_import_creates_items(self):
		make_project(PROJECT)
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as zf:
			for i in range(3):
				zf.writestr(f"shoot/photo-{i}.jpg", image_bytes(100 + i))
			zf.writestr("__MACOSX/._photo-0.jpg", b"junk")
			zf.writestr("notes.txt", b"ignore me")
		zip_url = make_file(buf.getvalue(), "shoot.zip", private=1)
		imp = frappe.get_doc(
			{
				"doctype": "Gallery Import",
				"project": PROJECT,
				"zip_file": zip_url,
				"media_type": "Photo",
				"source": "Own Photographer",
				"use_website": 1,
			}
		).insert()
		imp.submit()
		imp.reload()
		self.assertEqual(imp.import_status, "Completed", imp.import_log)
		self.assertEqual(imp.items_created, 3)
		items = frappe.get_all(
			"Gallery Item",
			filters={"project": PROJECT, "uploaded_via": "ZIP Import"},
			fields=["processing_status", "use_website"],
		)
		self.assertGreaterEqual(len(items), 3)
		self.assertTrue(all(i.processing_status == "Done" and i.use_website for i in items))
