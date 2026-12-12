import io

import frappe
from frappe.utils.file_manager import save_file
from PIL import Image

LOW_RESOLUTION_MIN_PIXELS = 1600 * 1200
DUPLICATE_HAMMING_THRESHOLD = 6

CROP_ASPECTS = {
	"crop_1_1": (1, 1),
	"crop_4_5": (4, 5),
	"crop_9_16": (9, 16),
	"crop_16_9": (16, 9),
}


def _load_image(file_url):
	file_doc = frappe.get_doc("File", {"file_url": file_url})
	return Image.open(io.BytesIO(file_doc.get_content())), file_doc


def _center_crop(image, aspect_w, aspect_h):
	"""Smart cropping (subject-aware) is a future enhancement (Risk R4) — this is a
	plain center crop to the target aspect ratio."""
	width, height = image.size
	target_ratio = aspect_w / aspect_h
	current_ratio = width / height

	if current_ratio > target_ratio:
		new_width = int(height * target_ratio)
		left = (width - new_width) // 2
		box = (left, 0, left + new_width, height)
	else:
		new_height = int(width / target_ratio)
		top = (height - new_height) // 2
		box = (0, top, width, top + new_height)

	return image.crop(box)


def _save_variant(image, gallery_item_name, suffix, fmt="JPEG"):
	buffer = io.BytesIO()
	image.convert("RGB").save(buffer, format=fmt, quality=88)
	buffer.seek(0)
	saved = save_file(
		fname=f"{gallery_item_name}-{suffix}.jpg",
		content=buffer.read(),
		dt="Gallery Item",
		dn=gallery_item_name,
		is_private=0,
	)
	return saved.file_url


def _strip_exif_keep_gps(image):
	"""EXIF is stripped from the public copy; GPS (if present) is read out first so
	site-progress photos can keep it internally (e.g. for a future map overlay)."""
	gps = None
	exif = image.getexif()
	if exif:
		gps_ifd = exif.get_ifd(0x8825) if hasattr(exif, "get_ifd") else None
		if gps_ifd:
			gps = dict(gps_ifd)

	clean = Image.new(image.mode, image.size)
	clean.putdata(list(image.getdata()))
	return clean, gps


def _perceptual_hash(image):
	import imagehash

	return str(imagehash.phash(image))


def _find_duplicate(gallery_item_name, project, phash):
	import imagehash

	candidates = frappe.get_all(
		"Gallery Item",
		filters={"project": project, "name": ["!=", gallery_item_name], "perceptual_hash": ["!=", ""]},
		fields=["name", "perceptual_hash", "creation"],
		order_by="creation asc",
	)
	this_hash = imagehash.hex_to_hash(phash)
	for candidate in candidates:
		if not candidate.perceptual_hash:
			continue
		distance = this_hash - imagehash.hex_to_hash(candidate.perceptual_hash)
		if distance <= DUPLICATE_HAMMING_THRESHOLD:
			return candidate.name
	return None


def process_gallery_item(gallery_item):
	doc = frappe.get_doc("Gallery Item", gallery_item)
	image, _file_doc = _load_image(doc.image)
	width, height = image.size

	clean_image, _gps = _strip_exif_keep_gps(image)
	phash = _perceptual_hash(clean_image)
	duplicate_of = _find_duplicate(doc.name, doc.project, phash)

	updates = {
		"width_px": width,
		"height_px": height,
		"is_low_resolution": 1 if (width * height) < LOW_RESOLUTION_MIN_PIXELS else 0,
		"perceptual_hash": phash,
		"is_duplicate_of": duplicate_of,
	}

	for fieldname, (aspect_w, aspect_h) in CROP_ASPECTS.items():
		cropped = _center_crop(clean_image, aspect_w, aspect_h)
		updates[fieldname] = _save_variant(cropped, doc.name, fieldname)

	updates["watermarked_image"] = _save_variant(_apply_watermark(clean_image), doc.name, "watermarked")

	doc.db_set(updates, notify=False)


def _apply_watermark(image):
	"""Text watermark placeholder until real per-brand logo assets exist (Phase 3b)."""
	from PIL import ImageDraw

	watermarked = image.convert("RGBA").copy()
	draw = ImageDraw.Draw(watermarked)
	width, height = watermarked.size
	margin = max(10, width // 40)
	text = "PRIME ESTATE"
	draw.text((margin, height - margin - 20), text, fill=(255, 255, 255, 160))
	return watermarked
