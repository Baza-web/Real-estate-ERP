import io

import frappe
from frappe.tests import IntegrationTestCase
from PIL import Image

from prime_estate.development.doctype.development_project.test_development_project import (
	make_development_project,
)
from prime_estate.utils.image_processing import process_gallery_item


def _make_test_image_file(attached_to, color=(200, 30, 30), size=(1920, 1280)):
	buffer = io.BytesIO()
	Image.new("RGB", size, color=color).save(buffer, format="JPEG")
	buffer.seek(0)
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{attached_to}.jpg",
			"content": buffer.read(),
			"is_private": 0,
		}
	).insert(ignore_permissions=True)
	return file_doc.file_url


def make_gallery_item(project, **kwargs):
	values = {
		"doctype": "Gallery Item",
		"project": project.name,
		"media_type": "Photo",
		"source": "Own Photographer",
		"status": "Uploaded",
	}
	values.update(kwargs)
	doc = frappe.get_doc(values)
	if not doc.image:
		doc.image = _make_test_image_file(frappe.generate_hash(length=8))
	return doc.insert()


class TestGalleryItem(IntegrationTestCase):
	def test_people_present_requires_consent_for_social_or_ads(self):
		project = make_development_project()
		with self.assertRaises(frappe.ValidationError):
			make_gallery_item(project, people_present=1, rights_social=1)

	def test_people_present_allowed_internal_without_consent(self):
		project = make_development_project()
		item = make_gallery_item(project, people_present=1, rights_internal=1)
		self.assertTrue(item.name)

	def test_disclaimer_set_for_artists_impression(self):
		project = make_development_project()
		item = make_gallery_item(project, is_artists_impression=1)
		self.assertEqual(item.get_disclaimer(), "Images are artist's impressions.")

		plain = make_gallery_item(project)
		self.assertIsNone(plain.get_disclaimer())

	def test_processing_generates_crops_and_hash(self):
		project = make_development_project()
		item = make_gallery_item(project)

		process_gallery_item(item.name)
		item.reload()

		self.assertTrue(item.crop_1_1)
		self.assertTrue(item.crop_4_5)
		self.assertTrue(item.crop_9_16)
		self.assertTrue(item.crop_16_9)
		self.assertTrue(item.watermarked_image)
		self.assertTrue(item.perceptual_hash)
		self.assertEqual(item.width_px, 1920)
		self.assertEqual(item.height_px, 1280)
		self.assertFalse(item.is_low_resolution)

	def test_low_resolution_flagged(self):
		project = make_development_project()
		item = make_gallery_item(project)
		item.image = _make_test_image_file(frappe.generate_hash(length=8), size=(400, 300))
		item.save()

		process_gallery_item(item.name)
		item.reload()
		self.assertTrue(item.is_low_resolution)

	def test_duplicate_detection(self):
		project = make_development_project()
		shared_url = _make_test_image_file(frappe.generate_hash(length=8), color=(10, 200, 10))

		first = make_gallery_item(project, image=shared_url)
		process_gallery_item(first.name)

		second = make_gallery_item(project, image=shared_url)
		process_gallery_item(second.name)
		second.reload()

		self.assertEqual(second.is_duplicate_of, first.name)
