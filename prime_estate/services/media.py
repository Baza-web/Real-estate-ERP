"""Gallery Item image processing: crops, EXIF handling, perceptual-hash
duplicate detection, resolution checks, and a heuristic tag-suggestion
placeholder (NOT a real vision model -- see _suggest_tags).
"""

import io
import json
import os

import frappe
from frappe.utils.file_manager import save_file
from PIL import Image

try:
	import imagehash
except ImportError:  # pragma: no cover - imagehash should always be installed
	imagehash = None

CROPS = {
	"crop_1_1": (1, 1),
	"crop_4_5": (4, 5),
	"crop_9_16": (9, 16),
	"crop_16_9": (16, 9),
}

#: Below this on the long edge, an image is flagged unsafe for paid ads.
LOW_RES_THRESHOLD_PX = 1600
DUPLICATE_HAMMING_DISTANCE = 6

ROOM_KEYWORDS = {
	"Living": ["living", "lounge", "hall"],
	"Kitchen": ["kitchen", "pantry"],
	"Bedroom": ["bedroom", "bed"],
	"Bathroom": ["bathroom", "bath", "toilet"],
	"Balcony": ["balcony", "terrace"],
}
TIME_KEYWORDS = {
	"Day": ["day", "morning", "noon"],
	"Dusk": ["dusk", "evening", "sunset", "golden"],
	"Night": ["night", "dark"],
}


def process_gallery_item(gallery_item: str) -> None:
	doc = frappe.get_doc("Gallery Item", gallery_item)
	if not doc.image:
		return

	file_doc = frappe.get_doc("File", {"file_url": doc.image})
	file_path = file_doc.get_full_path()

	with Image.open(file_path) as img:
		width, height = img.size
		gps_lat, gps_lng = _extract_gps(img)
		image_rgb = img.convert("RGB")

		updates = {
			"width": width,
			"height": height,
			"orientation": _orientation(width, height),
			"is_low_resolution": 1 if max(width, height) < LOW_RES_THRESHOLD_PX else 0,
			"exif_stripped": 1,
		}
		if gps_lat is not None and gps_lng is not None:
			# Float columns are NOT NULL in the DB, so only set these when GPS was
			# actually found -- leave them at their 0 default otherwise rather than
			# writing a fake (0, 0) "middle of the ocean" coordinate.
			updates["gps_lat"] = gps_lat
			updates["gps_lng"] = gps_lng

		if imagehash:
			phash = str(imagehash.average_hash(image_rgb))
			updates["perceptual_hash"] = phash
			duplicate = _find_duplicate(doc, phash)
			if duplicate:
				updates["duplicate_of"] = duplicate

		for fieldname, ratio in CROPS.items():
			cropped = _crop_to_ratio(image_rgb, ratio)
			updates[fieldname] = _attach_variant(doc, cropped, fieldname)

		updates["ai_suggested_tags"] = json.dumps(_suggest_tags(file_path))

	frappe.db.set_value("Gallery Item", doc.name, updates, update_modified=False)


def _orientation(width: int, height: int) -> str:
	if width == height:
		return "Square"
	return "Landscape" if width > height else "Portrait"


def _extract_gps(img):
	try:
		exif = img.getexif()
		gps_ifd = exif.get_ifd(0x8825)
		if not gps_ifd:
			return None, None

		def to_degrees(values, ref):
			d, m, s = (float(v) for v in values)
			degrees = d + m / 60 + s / 3600
			return -degrees if ref in ("S", "W") else degrees

		lat = to_degrees(gps_ifd.get(2), gps_ifd.get(1, "N"))
		lng = to_degrees(gps_ifd.get(4), gps_ifd.get(3, "E"))
		return lat, lng
	except Exception:
		return None, None


def _crop_to_ratio(image: Image.Image, ratio: tuple[int, int]) -> Image.Image:
	target_w, target_h = ratio
	width, height = image.size
	target_aspect = target_w / target_h
	current_aspect = width / height

	if current_aspect > target_aspect:
		new_width = int(height * target_aspect)
		left = (width - new_width) // 2
		box = (left, 0, left + new_width, height)
	else:
		new_height = int(width / target_aspect)
		top = (height - new_height) // 2
		box = (0, top, width, top + new_height)
	return image.crop(box)


def _attach_variant(doc, cropped_image: Image.Image, fieldname: str) -> str:
	buf = io.BytesIO()
	cropped_image.save(buf, format="JPEG", quality=85)
	file_doc = save_file(
		f"{doc.name}-{fieldname}.jpg",
		buf.getvalue(),
		"Gallery Item",
		doc.name,
		is_private=0,
	)
	return file_doc.file_url


def _find_duplicate(doc, phash: str) -> str | None:
	if not imagehash:
		return None
	candidates = frappe.get_all(
		"Gallery Item",
		filters={"project": doc.project, "name": ["!=", doc.name], "perceptual_hash": ["is", "set"]},
		fields=["name", "perceptual_hash"],
	)
	this_hash = imagehash.hex_to_hash(phash)
	for candidate in candidates:
		try:
			other_hash = imagehash.hex_to_hash(candidate.perceptual_hash)
		except ValueError, TypeError:
			continue
		if (this_hash - other_hash) <= DUPLICATE_HAMMING_DISTANCE:
			return candidate.name
	return None


def _suggest_tags(file_path: str) -> dict:
	"""Heuristic filename-keyword matching ONLY -- not a real vision model.
	Always surfaced via Gallery Item.ai_suggested_tags with
	tags_confirmed=0 until a human reviews and confirms them."""
	haystack = os.path.basename(file_path).lower()
	tags = {"room_type": None, "time_of_day": None}
	for room_type, keywords in ROOM_KEYWORDS.items():
		if any(keyword in haystack for keyword in keywords):
			tags["room_type"] = room_type
			break
	for time_of_day, keywords in TIME_KEYWORDS.items():
		if any(keyword in haystack for keyword in keywords):
			tags["time_of_day"] = time_of_day
			break
	return tags


def alt_text(gallery_item) -> str:
	"""Caption/alt text helper: artist's-impression items always carry the
	disclaimer, wherever this is used (public pages, Creative Hub later)."""
	doc = gallery_item if hasattr(gallery_item, "as_dict") else frappe.get_doc("Gallery Item", gallery_item)
	text = doc.free_tags or doc.media_type
	if doc.is_artist_impression:
		text = f"{text} (artist's impression)"
	return text
