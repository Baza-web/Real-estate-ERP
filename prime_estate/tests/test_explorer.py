import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import explorer
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestExplorerPublicUnit(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix, published=1, explorer_enabled=1)
		self.product = make_product(self.project.name, self.suffix)

	def test_available_unit_exposes_its_price(self):
		unit = make_unit(
			self.project.name,
			self.product.name,
			self.suffix,
			status="Available",
			list_price=12_000_000,
			notes="Internal note that must never reach a guest.",
		)

		public = explorer.public_unit(unit.name)
		self.assertEqual(public["list_price"], 12_000_000)

	def test_non_available_unit_never_exposes_a_price(self):
		for status in ("Held", "Reserved", "Booked", "Agreement Signed", "Blocked"):
			with self.subTest(status=status):
				unit = make_unit(
					self.project.name,
					self.product.name,
					f"{self.suffix}-{status.lower()}",
					status=status,
					list_price=12_000_000,
				)
				public = explorer.public_unit(unit.name)
				self.assertIsNone(public["list_price"])

	def test_internal_notes_are_never_in_the_public_payload(self):
		unit = make_unit(
			self.project.name,
			self.product.name,
			self.suffix,
			status="Available",
			list_price=1,
			notes="Buyer called twice, very pushy, internal only.",
		)

		public = explorer.public_unit(unit.name)
		self.assertNotIn("notes", public)

	def test_unpublished_project_is_not_exposed(self):
		self.project.published = 0
		self.project.save(ignore_permissions=True)

		with self.assertRaises(frappe.PermissionError):
			explorer.public_project(self.project.name)

	def test_get_unit_guest_endpoint_hides_price_for_non_available(self):
		unit = make_unit(
			self.project.name,
			self.product.name,
			self.suffix,
			status="Booked",
			list_price=5_000_000,
		)

		result = explorer.get_unit(unit.unit_code)
		self.assertIsNone(result["list_price"])

	def test_get_unit_guest_endpoint_hides_units_of_unpublished_projects(self):
		self.project.published = 0
		self.project.save(ignore_permissions=True)
		unit = make_unit(self.project.name, self.product.name, self.suffix, status="Available", list_price=1)

		with self.assertRaises(frappe.DoesNotExistError):
			explorer.get_unit(unit.unit_code)

	def test_get_version_changes_after_a_unit_transition(self):
		from prime_estate.services import unit_status

		unit = make_unit(self.project.name, self.product.name, self.suffix, status="Available")

		version_before = explorer.get_version(self.project.name)
		unit_status.transition(unit.name, "Held")
		version_after = explorer.get_version(self.project.name)

		self.assertGreater(version_after, version_before)

	def test_get_version_requires_a_published_project(self):
		self.project.published = 0
		self.project.save(ignore_permissions=True)

		with self.assertRaises(frappe.DoesNotExistError):
			explorer.get_version(self.project.name)
