"""docs/PHASE3_PLAN.md 3g's test plan: sunlight-hours-per-unit estimate."""

import json

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import explorer, sunlight
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit

COLOMBO_GEOLOCATION = json.dumps(
	{
		"type": "FeatureCollection",
		"features": [
			{"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [79.861, 6.927]}}
		],
	}
)


class TestEstimateSunExposure(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix, map_location=COLOMBO_GEOLOCATION)

	def test_a_facing_direction_gets_the_expected_seasonal_buckets(self):
		result = sunlight.estimate_sun_exposure(self.project.name, "East")
		self.assertEqual(result["seasons"]["equinox"]["exposure"], "Morning sun")
		self.assertEqual(result["seasons"]["equinox"]["direct_sun_hours"], 5)

	def test_a_direction_with_no_direct_sun_that_season_is_still_reported(self):
		result = sunlight.estimate_sun_exposure(self.project.name, "South")
		self.assertEqual(result["seasons"]["june_solstice"]["exposure"], "Low direct sun")
		self.assertEqual(result["seasons"]["june_solstice"]["direct_sun_hours"], 0)

	def test_every_result_carries_the_estimate_disclaimer(self):
		result = sunlight.estimate_sun_exposure(self.project.name, "North")
		self.assertIn("doesn't account for shading", result["disclaimer"])

	def test_returns_none_for_no_facing_given(self):
		self.assertIsNone(sunlight.estimate_sun_exposure(self.project.name, None))
		self.assertIsNone(sunlight.estimate_sun_exposure(self.project.name, ""))

	def test_returns_none_for_an_unrecognised_facing(self):
		self.assertIsNone(sunlight.estimate_sun_exposure(self.project.name, "Sideways"))

	def test_returns_none_when_the_project_has_no_map_location(self):
		project = make_project(f"{self.suffix}-nomap")
		self.assertIsNone(sunlight.estimate_sun_exposure(project.name, "East"))


class TestExplorerIncludesSunExposure(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(
			self.suffix, published=1, explorer_enabled=1, map_location=COLOMBO_GEOLOCATION
		)
		self.product = make_product(self.project.name, self.suffix)

	def test_public_unit_includes_a_sun_exposure_estimate(self):
		unit = make_unit(
			self.project.name, self.product.name, self.suffix, status="Available", facing="East"
		)
		public = explorer.public_unit(unit.name)
		self.assertIsNotNone(public["sun_exposure"])
		self.assertEqual(public["sun_exposure"]["facing"], "East")

	def test_public_unit_with_no_facing_has_no_sun_exposure(self):
		unit = make_unit(self.project.name, self.product.name, self.suffix, status="Available")
		public = explorer.public_unit(unit.name)
		self.assertIsNone(public["sun_exposure"])
