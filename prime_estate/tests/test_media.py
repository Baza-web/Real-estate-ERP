import io

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.file_manager import save_file
from PIL import Image, ImageDraw

from prime_estate.services import media
from prime_estate.tests import ensure_test_company, make_gallery_item, make_project


def _jpeg_bytes(color, size=(1920, 1080)):
	buf = io.BytesIO()
	Image.new("RGB", size, color).save(buf, format="JPEG")
	return buf.getvalue()


def _patterned_jpeg_bytes(seed, size=(1920, 1080)):
	"""A flat colour has no internal brightness variance, so average_hash
	cannot tell two different flat colours apart (every 8x8 downscaled cell
	equals the image mean either way) -- that is a property of the hashing
	algorithm, not a bug in our duplicate-detection code. Use an image with
	real structure whenever a test needs two genuinely distinguishable
	hashes."""
	img = Image.new("RGB", size, (255, 255, 255))
	draw = ImageDraw.Draw(img)
	rng_x = seed % size[0]
	rng_y = (seed * 7) % size[1]
	draw.rectangle([0, 0, rng_x, rng_y], fill=(seed % 256, (seed * 3) % 256, (seed * 5) % 256))
	draw.ellipse([size[0] - rng_x, size[1] - rng_y, size[0], size[1]], fill=(seed % 256, 10, 10))
	buf = io.BytesIO()
	img.save(buf, format="JPEG")
	return buf.getvalue()


class TestMedia(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)

	def _attach_and_process(self, item, color=(10, 20, 30), size=(1920, 1080), image_bytes=None):
		file_doc = save_file(
			f"{item.name}.jpg",
			image_bytes or _jpeg_bytes(color, size),
			"Gallery Item",
			item.name,
			is_private=0,
		)
		item.image = file_doc.file_url
		item.save(ignore_permissions=True)
		media.process_gallery_item(item.name)
		item.reload()
		return item

	def test_alt_text_always_carries_the_disclaimer_for_artist_impressions(self):
		item = make_gallery_item(
			self.project.name, self.suffix, media_type="Render", is_artist_impression=1, free_tags="Pool deck"
		)
		self.assertIn("artist's impression", media.alt_text(item))

	def test_alt_text_has_no_disclaimer_for_real_photos(self):
		item = make_gallery_item(
			self.project.name, self.suffix, media_type="Photo", is_artist_impression=0, free_tags="Pool deck"
		)
		self.assertNotIn("artist's impression", media.alt_text(item))

	def test_processing_populates_dimensions_and_crops(self):
		item = make_gallery_item(self.project.name, self.suffix)
		item = self._attach_and_process(item)

		self.assertEqual(item.width, 1920)
		self.assertEqual(item.height, 1080)
		self.assertEqual(item.orientation, "Landscape")
		self.assertTrue(item.exif_stripped)
		for fieldname in ("crop_1_1", "crop_4_5", "crop_9_16", "crop_16_9"):
			self.assertTrue(getattr(item, fieldname), f"{fieldname} was not generated")

	def test_low_resolution_flag(self):
		item = make_gallery_item(self.project.name, self.suffix)
		item = self._attach_and_process(item, size=(800, 600))
		self.assertEqual(item.is_low_resolution, 1)

	def test_duplicate_detection_flags_visually_identical_images(self):
		item_a = make_gallery_item(self.project.name, f"{self.suffix}-a")
		item_a = self._attach_and_process(item_a, color=(200, 50, 50))

		item_b = make_gallery_item(self.project.name, f"{self.suffix}-b")
		item_b = self._attach_and_process(item_b, color=(200, 50, 50))

		self.assertEqual(item_b.duplicate_of, item_a.name)

	def test_distinct_images_are_not_flagged_as_duplicates(self):
		item_a = make_gallery_item(self.project.name, f"{self.suffix}-a")
		item_a = self._attach_and_process(item_a, image_bytes=_patterned_jpeg_bytes(11))

		item_b = make_gallery_item(self.project.name, f"{self.suffix}-b")
		item_b = self._attach_and_process(item_b, image_bytes=_patterned_jpeg_bytes(733))

		self.assertFalse(item_b.duplicate_of)

	def test_missing_gps_leaves_lat_lng_at_default_instead_of_erroring(self):
		# Regression test: Float columns are NOT NULL in the DB. A plain JPEG
		# with no EXIF GPS block used to raise IntegrityError here.
		item = make_gallery_item(self.project.name, self.suffix)
		item = self._attach_and_process(item)
		self.assertEqual(item.gps_lat, 0)
		self.assertEqual(item.gps_lng, 0)
