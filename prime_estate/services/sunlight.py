"""Phase 3g (docs/PHASE3_PLAN.md): an orientation + location *estimate* of how much direct
sun a unit gets -- not a shadow-traced render.

Looking at SeanWong17/building-sunlight-simulator (a standalone browser tool, studied as a
design reference only, same rule this app already applies to House3D in services/floorplan.py)
confirmed the idea is worth having, but there is nothing here to ray-trace against: we have no
building massing or neighbour geometry (Building only records total_floors as informational
text, not real heights -- see docs/PHASE3_PLAN.md's own risk note). So this stays a sun-position
calculation against a unit's compass `facing` and its project's map location, with a visible
disclaimer on anything a guest sees.

This app is scoped to Sri Lankan developments only (see the `sri_lanka` module), so the sun
calculation is pinned to Asia/Colombo rather than trying to derive a timezone from the project's
coordinates.
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import frappe
from astral import LocationInfo
from astral.sun import azimuth, elevation

SRI_LANKA_TZ = ZoneInfo("Asia/Colombo")

FACING_TO_AZIMUTH = {
	"North": 0,
	"North-East": 45,
	"East": 90,
	"South-East": 135,
	"South": 180,
	"South-West": 225,
	"West": 270,
	"North-West": 315,
}

# How many degrees either side of a unit's facing direction still counts as "direct sun".
DIRECT_SUN_ARC_DEGREES = 90

# month, day pairs for the 3 reference dates -- the year is filled in against "today" so the
# estimate never goes stale.
REFERENCE_DATES = {
	"june_solstice": (6, 21),
	"december_solstice": (12, 21),
	"equinox": (3, 20),
}

# Daylight hours to sample, local time.
SAMPLE_HOURS = range(6, 19)

DISCLAIMER = (
	"Estimate based on orientation and location only -- doesn't account for shading from the "
	"building's own shape, floor level, or neighbouring buildings."
)


def _lat_lon(geolocation_json: str | None) -> tuple[float, float] | None:
	if not geolocation_json:
		return None
	try:
		data = json.loads(geolocation_json)
		lon, lat = data["features"][0]["geometry"]["coordinates"]
		return lat, lon
	except (ValueError, KeyError, IndexError, TypeError):
		return None


def _in_direct_sun(sun_azimuth: float, sun_elevation: float, facing_azimuth: float) -> bool:
	if sun_elevation <= 0:
		return False
	diff = abs((sun_azimuth - facing_azimuth + 180) % 360 - 180)
	return diff <= DIRECT_SUN_ARC_DEGREES / 2


def _bucket(lit_hours: list[int]) -> str:
	if not lit_hours:
		return "Low direct sun"
	if len(lit_hours) >= 10:
		return "All-day sun"
	if max(lit_hours) < 12:
		return "Morning sun"
	if min(lit_hours) >= 12:
		return "Afternoon sun"
	return "Morning and afternoon sun"


@frappe.whitelist()
def estimate_sun_exposure(project: str, facing: str | None = None) -> dict | None:
	"""A qualitative, per-season estimate of a unit's direct-sun exposure, from its compass
	`facing` and the project's `map_location` only. Returns None (never a guessed default)
	when either input is missing.
	"""
	if not facing or facing not in FACING_TO_AZIMUTH:
		return None

	coords = _lat_lon(frappe.db.get_value("Development Project", project, "map_location"))
	if not coords:
		return None
	lat, lon = coords

	observer = LocationInfo(latitude=lat, longitude=lon).observer
	facing_azimuth = FACING_TO_AZIMUTH[facing]
	year = frappe.utils.now_datetime().year

	seasons = {}
	for season, (month, day) in REFERENCE_DATES.items():
		lit_hours = []
		for hour in SAMPLE_HOURS:
			moment = datetime(year, month, day, hour, tzinfo=SRI_LANKA_TZ)
			sun_az = azimuth(observer, moment)
			sun_el = elevation(observer, moment)
			if _in_direct_sun(sun_az, sun_el, facing_azimuth):
				lit_hours.append(hour)
		seasons[season] = {
			"direct_sun_hours": len(lit_hours),
			"exposure": _bucket(lit_hours),
		}

	return {
		"facing": facing,
		"seasons": seasons,
		"disclaimer": DISCLAIMER,
	}
