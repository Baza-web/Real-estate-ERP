import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from prime_estate.services import picker
from prime_estate.tests import ensure_test_company, make_gallery_item, make_project


class TestPicker(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)

	def test_only_approved_items_are_returned(self):
		make_gallery_item(self.project.name, self.suffix, status="Approved for Use", usage_rights="Website")
		make_gallery_item(
			self.project.name, f"{self.suffix}-draft", status="Uploaded", usage_rights="Website"
		)

		result = picker.get_gallery_items(project=self.project.name, channel="Website")
		self.assertEqual(len(result), 1)

	def test_channel_hierarchy_is_respected(self):
		# Internal-only item must never surface on the public Website channel.
		make_gallery_item(self.project.name, self.suffix, status="Approved for Use", usage_rights="Internal")
		# An Ads-cleared item covers every narrower channel, Website included.
		make_gallery_item(
			self.project.name, f"{self.suffix}-ads", status="Approved for Use", usage_rights="Ads"
		)

		result = picker.get_gallery_items(project=self.project.name, channel="Website")
		rights = {item.usage_rights for item in result}
		self.assertNotIn("Internal", rights)
		self.assertIn("Ads", rights)

	def test_expired_usage_rights_are_excluded(self):
		make_gallery_item(
			self.project.name,
			self.suffix,
			status="Approved for Use",
			usage_rights="Website",
			usage_rights_expiry=add_days(today(), -1),
		)

		result = picker.get_gallery_items(project=self.project.name, channel="Website")
		self.assertEqual(len(result), 0)

	def test_people_without_consent_are_excluded(self):
		make_gallery_item(
			self.project.name,
			self.suffix,
			status="Approved for Use",
			usage_rights="Website",
			has_people=1,
			consent=None,
		)

		result = picker.get_gallery_items(project=self.project.name, channel="Website")
		self.assertEqual(len(result), 0)

	def test_people_with_expired_consent_are_excluded(self):
		consent = frappe.new_doc("Media Consent")
		consent.person_name = f"Test Person {self.suffix}"
		consent.consent_type = "Model Release"
		consent.consent_file = "/files/does-not-need-to-exist.txt"
		consent.granted_on = add_days(today(), -400)
		consent.expires_on = add_days(today(), -1)
		consent.insert(ignore_permissions=True)

		make_gallery_item(
			self.project.name,
			self.suffix,
			status="Approved for Use",
			usage_rights="Website",
			has_people=1,
			consent=consent.name,
		)

		result = picker.get_gallery_items(project=self.project.name, channel="Website")
		self.assertEqual(len(result), 0)

	def test_people_with_valid_consent_are_included(self):
		consent = frappe.new_doc("Media Consent")
		consent.person_name = f"Test Person {self.suffix}"
		consent.consent_type = "Model Release"
		consent.consent_file = "/files/does-not-need-to-exist.txt"
		consent.granted_on = today()
		consent.insert(ignore_permissions=True)

		make_gallery_item(
			self.project.name,
			self.suffix,
			status="Approved for Use",
			usage_rights="Website",
			has_people=1,
			consent=consent.name,
		)

		result = picker.get_gallery_items(project=self.project.name, channel="Website")
		self.assertEqual(len(result), 1)
