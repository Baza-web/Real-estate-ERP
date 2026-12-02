"""Gallery media processing (BUILD_PROMPT 3A).

On upload (background job):
- read size, orientation, file size; flag low resolution for Ads
- read EXIF capture time + GPS (kept internally), then strip EXIF from every rendition
- generate crops 1:1, 4:5, 9:16, 16:9 with a "smart" centre of interest, plus Web + Thumbnail
- add a watermarked variant when a watermark logo is configured
- perceptual hash (64-bit dHash) and duplicate detection within the project
- optional AI tag suggestions (never applied automatically)
"""

import io
import os

import frappe
import numpy as np
from frappe.utils import cint, flt, get_datetime, getdate, now_datetime, today
from PIL import ExifTags, Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif"}
CROPS = {"1:1": (1, 1), "4:5": (4, 5), "9:16": (9, 16), "16:9": (16, 9)}
MAX_CROP_LONG_SIDE = 2048
WEB_LONG_SIDE = 2048
THUMB_LONG_SIDE = 480
JPEG_QUALITY = 85


# ----------------------------------------------------------------------------- entry points
def enqueue_processing(item_name):
	frappe.enqueue(
		"prime_estate.services.media.process_gallery_item",
		queue="long",
		item_name=item_name,
		enqueue_after_commit=True,
		now=bool(frappe.flags.in_test or frappe.flags.in_install or frappe.flags.process_media_now),
	)


def process_gallery_item(item_name):
	doc = frappe.get_doc("Gallery Item", item_name)
	if not doc.file or not is_image_url(doc.file):
		_update(doc, processing_status="Skipped", processing_error=None)
		return

	_update(doc, processing_status="Processing", processing_error=None)
	try:
		result = process_image(doc)
	except Exception as e:
		frappe.db.rollback()
		doc = frappe.get_doc("Gallery Item", item_name)
		_update(doc, processing_status="Failed", processing_error=str(e)[:1000])
		frappe.log_error(title=f"Gallery processing failed: {item_name}")
		return

	doc = frappe.get_doc("Gallery Item", item_name)
	_remove_old_renditions(doc)
	doc.set("renditions", [])
	for r in result["renditions"]:
		doc.append("renditions", r)
	for key, value in result["fields"].items():
		doc.set(key, value)
	doc.processing_status = "Done"
	doc.flags.skip_media_processing = True
	doc.flags.ignore_permissions = True
	doc.save()

	if doc.duplicate_of:
		frappe.publish_realtime(
			"msgprint",
			{"message": f"{doc.name} looks like a duplicate of {doc.duplicate_of}", "indicator": "orange"},
			user=doc.owner,
		)
	maybe_suggest_tags(doc.name)


# ----------------------------------------------------------------------------- core
def process_image(doc):
	settings = frappe.get_cached_doc("Catalogue Settings")
	file_doc = _get_file_doc(doc.file)
	path = file_doc.get_full_path()
	file_size_kb = cint(os.path.getsize(path) / 1024)

	with Image.open(path) as raw:
		exif_fields = read_exif(raw)
		img = ImageOps.exif_transpose(raw)
		img = _to_rgb(img)

	width, height = img.size
	fields = {
		"width": width,
		"height": height,
		"file_size_kb": file_size_kb,
		"orientation": orientation_of(width, height),
		"low_resolution": int(
			width < cint(settings.min_ad_width or 1080) or height < cint(settings.min_ad_height or 1080)
		),
		"dhash": dhash_hex(img),
		**exif_fields,
	}
	fields["duplicate_of"] = find_duplicate(
		doc, fields["dhash"], cint(settings.duplicate_hash_threshold or 6)
	)

	is_private = 0 if (doc.use_website or doc.use_social or doc.use_ads) else 1
	base = os.path.splitext(os.path.basename(file_doc.file_name or doc.name))[0][:60]
	renditions = []

	for label, ratio in CROPS.items():
		crop = smart_crop(img, ratio)
		crop = _limit(crop, MAX_CROP_LONG_SIDE)
		renditions.append(_save_rendition(doc, crop, label, f"{base}-{label.replace(':', 'x')}", is_private))

	web = _limit(img, WEB_LONG_SIDE)
	renditions.append(_save_rendition(doc, web, "Web", f"{base}-web", is_private))
	renditions.append(
		_save_rendition(doc, _limit(img, THUMB_LONG_SIDE), "Thumbnail", f"{base}-thumb", is_private)
	)

	if settings.watermark_logo:
		marked = apply_watermark(web, settings.watermark_logo, flt(settings.watermark_opacity or 60) / 100)
		if marked is not None:
			renditions.append(_save_rendition(doc, marked, "Watermarked", f"{base}-wm", is_private))

	return {"fields": fields, "renditions": renditions}


# ----------------------------------------------------------------------------- helpers: image maths
def orientation_of(width, height):
	if not width or not height:
		return None
	ratio = width / height
	if 0.95 <= ratio <= 1.05:
		return "Square"
	return "Landscape" if ratio > 1 else "Portrait"


def dhash_hex(img, size=8):
	"""64-bit difference hash: robust to resizing, compression and small colour changes."""
	gray = img.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
	px = np.asarray(gray, dtype=np.int16)
	bits = (px[:, 1:] > px[:, :-1]).flatten()
	value = 0
	for bit in bits:
		value = (value << 1) | int(bit)
	return f"{value:016x}"


def hamming(a, b):
	return bin(int(a, 16) ^ int(b, 16)).count("1")


def find_duplicate(doc, hash_hex, threshold):
	candidates = frappe.get_all(
		"Gallery Item",
		filters={"project": doc.project, "name": ["!=", doc.name], "dhash": ["is", "set"]},
		fields=["name", "dhash", "creation"],
		order_by="creation asc",
	)
	for c in candidates:
		try:
			if hamming(hash_hex, c.dhash) <= threshold:
				return c.name
		except ValueError:
			continue
	return None


def smart_crop(img, ratio):
	"""Crop to `ratio` keeping the region with the most visual detail (edge energy).

	The crop always spans the full image along one axis, so we only slide the window along
	the other axis and pick the position with the highest summed gradient energy.
	"""
	rw, rh = ratio
	w, h = img.size
	target = rw / rh
	if abs((w / h) - target) < 1e-3:
		return img.copy()

	if w / h > target:  # too wide → choose x
		crop_w, crop_h = round(h * target), h
	else:  # too tall → choose y
		crop_w, crop_h = w, round(w / target)

	# energy map on a small copy for speed
	scale = 256 / max(w, h)
	small = img.convert("L").resize((max(1, round(w * scale)), max(1, round(h * scale))))
	a = np.asarray(small, dtype=np.float32)
	gx = np.abs(np.diff(a, axis=1, prepend=a[:, :1]))
	gy = np.abs(np.diff(a, axis=0, prepend=a[:1, :]))
	energy = gx + gy

	if crop_w < w:
		profile = energy.sum(axis=0)
		win = max(1, round(crop_w * scale))
		offset = _best_window(profile, win)
		x = min(max(0, round(offset / scale)), w - crop_w)
		box = (x, 0, x + crop_w, crop_h)
	else:
		profile = energy.sum(axis=1)
		win = max(1, round(crop_h * scale))
		offset = _best_window(profile, win)
		y = min(max(0, round(offset / scale)), h - crop_h)
		box = (0, y, crop_w, y + crop_h)
	return img.crop(box)


def _best_window(profile, win):
	if win >= len(profile):
		return 0
	csum = np.concatenate([[0.0], np.cumsum(profile)])
	sums = csum[win:] - csum[:-win]
	# prefer the centre when energy is flat (e.g. plain renders)
	centre = (len(profile) - win) / 2
	bias = 1 - 0.15 * (np.abs(np.arange(len(sums)) - centre) / max(centre, 1))
	return int(np.argmax(sums * bias))


def apply_watermark(img, logo_url, opacity):
	try:
		logo_path = _get_file_doc(logo_url).get_full_path()
		with Image.open(logo_path) as logo_raw:
			logo = logo_raw.convert("RGBA")
	except Exception:
		frappe.log_error(title="Watermark logo could not be read")
		return None
	base = img.convert("RGBA")
	target_w = max(32, base.width // 6)
	logo = logo.resize((target_w, max(1, round(logo.height * target_w / logo.width))))
	alpha = logo.getchannel("A").point(lambda v: int(v * opacity))
	logo.putalpha(alpha)
	margin = max(8, base.width // 40)
	base.alpha_composite(logo, (base.width - logo.width - margin, base.height - logo.height - margin))
	return base.convert("RGB")


def read_exif(img):
	out = {"taken_on": None, "gps_latitude": None, "gps_longitude": None}
	try:
		exif = img.getexif()
	except Exception:
		return out
	if not exif:
		return out
	try:
		sub = exif.get_ifd(ExifTags.IFD.Exif)
		dt = sub.get(ExifTags.Base.DateTimeOriginal) or exif.get(ExifTags.Base.DateTime)
		if dt:
			out["taken_on"] = get_datetime(str(dt).replace(":", "-", 2))
	except Exception:
		pass
	try:
		gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
		if gps:
			lat = _dms_to_deg(gps.get(2), gps.get(1))
			lng = _dms_to_deg(gps.get(4), gps.get(3))
			if lat is not None and lng is not None:
				out["gps_latitude"], out["gps_longitude"] = round(lat, 6), round(lng, 6)
	except Exception:
		pass
	return out


def _dms_to_deg(dms, ref):
	if not dms:
		return None
	d, m, s = (float(x) for x in dms)
	deg = d + m / 60 + s / 3600
	if ref in ("S", "W", b"S", b"W"):
		deg = -deg
	return deg


# ----------------------------------------------------------------------------- helpers: files
def is_image_url(url):
	return os.path.splitext((url or "").split("?")[0].lower())[1] in IMAGE_EXTENSIONS


def _get_file_doc(file_url):
	name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not name:
		frappe.throw(f"File {file_url} not found")
	return frappe.get_doc("File", name)


def _to_rgb(img):
	if img.mode in ("RGBA", "LA", "P"):
		img = img.convert("RGBA")
		bg = Image.new("RGB", img.size, (255, 255, 255))
		bg.paste(img, mask=img.getchannel("A"))
		return bg
	return img.convert("RGB")


def _limit(img, long_side):
	w, h = img.size
	if max(w, h) <= long_side:
		return img
	scale = long_side / max(w, h)
	return img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS)


def _save_rendition(doc, img, label, stem, is_private):
	buf = io.BytesIO()
	img.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)  # no exif → stripped
	f = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{stem}.jpg",
			"content": buf.getvalue(),
			"attached_to_doctype": "Gallery Item",
			"attached_to_name": doc.name,
			"is_private": is_private,
		}
	)
	f.flags.ignore_permissions = True
	f.insert()
	return {"rendition": label, "file_url": f.file_url, "width": img.width, "height": img.height}


def _remove_old_renditions(doc):
	for r in doc.get("renditions") or []:
		if not r.file_url or r.file_url == doc.file:
			continue
		for name in frappe.get_all(
			"File", filters={"file_url": r.file_url, "attached_to_name": doc.name}, pluck="name"
		):
			frappe.delete_doc("File", name, ignore_permissions=True, force=True)


def _update(doc, **values):
	frappe.db.set_value("Gallery Item", doc.name, values, update_modified=False)
	if not frappe.flags.in_test:
		frappe.db.commit()  # make "Processing"/"Failed" visible to users while the job runs


# ----------------------------------------------------------------------------- scheduled
def flag_expired_rights():
	frappe.db.sql(
		"""update `tabGallery Item` set rights_expired = 1
		where rights_expiry is not null and rights_expiry < %s and rights_expired = 0""",
		today(),
	)
	frappe.db.sql(
		"""update `tabGallery Item` set rights_expired = 0
		where (rights_expiry is null or rights_expiry >= %s) and rights_expired = 1""",
		today(),
	)


# ----------------------------------------------------------------------------- AI suggestions
def maybe_suggest_tags(item_name):
	settings = frappe.get_cached_doc("Catalogue Settings")
	if not settings.enable_ai_tagging or frappe.flags.in_test:
		return
	from prime_estate.services.ai_tagging import suggest_tags

	try:
		suggestion = suggest_tags(item_name)
	except Exception:
		frappe.log_error(title=f"AI tag suggestion failed: {item_name}")
		return
	if suggestion:
		frappe.db.set_value("Gallery Item", item_name, "ai_suggested_tags", suggestion, update_modified=False)
