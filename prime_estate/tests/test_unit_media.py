import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import unit_media
from prime_estate.tests import ensure_test_company, make_gallery_item, make_product, make_project, make_unit


class TestGetUnitMedia(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix, status="Available")

	def test_approved_video_is_returned(self):
		make_gallery_item(
			self.project.name,
			self.suffix,
			property_unit=self.unit.name,
			media_type="Video",
			video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
			status="Approved for Use",
		)

		result = unit_media.get_unit_media(self.unit.name)
		self.assertEqual(len(result["videos"]), 1)
		self.assertEqual(result["videos"][0]["video_url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

	def test_unit_with_no_gallery_items_returns_empty(self):
		result = unit_media.get_unit_media(self.unit.name)
		self.assertEqual(result["videos"], [])
		self.assertEqual(result["photos"], [])

	def test_video_not_yet_approved_is_excluded(self):
		make_gallery_item(
			self.project.name,
			self.suffix,
			property_unit=self.unit.name,
			media_type="Video",
			video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
			status="Uploaded",
		)

		result = unit_media.get_unit_media(self.unit.name)
		self.assertEqual(result["videos"], [])

	def test_video_for_a_different_unit_is_excluded(self):
		other_unit = make_unit(
			self.project.name, self.product.name, f"{self.suffix}-other", status="Available"
		)
		make_gallery_item(
			self.project.name,
			self.suffix,
			property_unit=other_unit.name,
			media_type="Video",
			video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
			status="Approved for Use",
		)

		result = unit_media.get_unit_media(self.unit.name)
		self.assertEqual(result["videos"], [])

	def test_approved_photos_are_returned_separately_from_videos(self):
		make_gallery_item(
			self.project.name,
			self.suffix,
			property_unit=self.unit.name,
			media_type="Photo",
			image="/files/unit-photo.jpg",
			status="Approved for Use",
		)

		result = unit_media.get_unit_media(self.unit.name)
		self.assertEqual(len(result["photos"]), 1)
		self.assertEqual(result["videos"], [])

	def test_photo_without_an_image_is_excluded(self):
		make_gallery_item(
			self.project.name,
			self.suffix,
			property_unit=self.unit.name,
			media_type="Photo",
			status="Approved for Use",
		)

		result = unit_media.get_unit_media(self.unit.name)
		self.assertEqual(result["photos"], [])
