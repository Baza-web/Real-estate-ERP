"""Optional AI tag suggestions for gallery items.

Only *suggests*: the result is written to `ai_suggested_tags` (read-only) and a person
copies what is right into the real tag fields. Disabled unless Catalogue Settings has
`enable_ai_tagging` and an API key.
"""

import base64
import json

import frappe
import requests

ROOM_TYPES = [
	"Living",
	"Dining",
	"Kitchen",
	"Bedroom",
	"Bathroom",
	"Balcony",
	"Lobby",
	"Pool",
	"Gym",
	"Garden",
	"Rooftop",
	"Exterior",
	"Aerial",
	"Neighbourhood",
	"Other",
]

PROMPT = (
	"You tag real estate marketing images for a Sri Lankan property developer. "
	"Look at the image and reply with JSON only: "
	'{"room_type": one of %s or null, "time_of_day": "Day"|"Dusk"|"Night"|null, '
	'"people_present": true|false, "looks_like_render": true|false, "tags": [up to 6 short lowercase tags]}'
) % json.dumps(ROOM_TYPES)


def suggest_tags(item_name):
	settings = frappe.get_single("Catalogue Settings")
	api_key = settings.get_password("ai_api_key", raise_exception=False)
	if not api_key:
		return None

	doc = frappe.get_doc("Gallery Item", item_name)
	thumb = next((r.file_url for r in doc.renditions if r.rendition == "Thumbnail"), None) or doc.file
	file_name = frappe.db.get_value("File", {"file_url": thumb}, "name")
	content = frappe.get_doc("File", file_name).get_content()

	resp = requests.post(
		"https://api.anthropic.com/v1/messages",
		headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
		json={
			"model": settings.ai_model or "claude-sonnet-5-5",
			"max_tokens": 300,
			"messages": [
				{
					"role": "user",
					"content": [
						{
							"type": "image",
							"source": {
								"type": "base64",
								"media_type": "image/jpeg",
								"data": base64.b64encode(content).decode(),
							},
						},
						{"type": "text", "text": PROMPT},
					],
				}
			],
		},
		timeout=60,
	)
	resp.raise_for_status()
	text = "".join(block.get("text", "") for block in resp.json().get("content", []))
	start, end = text.find("{"), text.rfind("}")
	data = json.loads(text[start : end + 1])
	parts = []
	if data.get("room_type"):
		parts.append(f"room: {data['room_type']}")
	if data.get("time_of_day"):
		parts.append(f"time: {data['time_of_day']}")
	if data.get("people_present"):
		parts.append("people present — check consent")
	if data.get("looks_like_render"):
		parts.append("looks like a render — check artist's impression flag")
	if data.get("tags"):
		parts.append("tags: " + ", ".join(map(str, data["tags"][:6])))
	return "\n".join(parts) or None
