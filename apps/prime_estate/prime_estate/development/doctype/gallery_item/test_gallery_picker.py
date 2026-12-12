import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from prime_estate.api.gallery import get_eligible_media
from prime_estate.development.doctype.development_project.test_development_project import (
	make_development_project,
)
from prime_estate.development.doctype.gallery_item.test_gallery_item import make_gallery_item


class TestGalleryPicker(IntegrationTestCase):
	def test_picker_hides_unapproved_expired_wrong_channel_and_no_consent(self):
		project = make_development_project()

		approved_website = make_gallery_item(
			project, status="Approved for use", rights_website=1, title="Should show"
		)
		make_gallery_item(project, status="Uploaded", rights_website=1, title="Not approved")
		make_gallery_item(
			project,
			status="Approved for use",
			rights_website=1,
			rights_expiry=add_days(today(), -1),
			title="Expired",
		)
		make_gallery_item(project, status="Approved for use", rights_social=1, title="Wrong channel")

		customer = frappe.get_doc(
			{"doctype": "Customer", "customer_name": f"Test Buyer {frappe.generate_hash(length=4)}"}
		).insert(ignore_permissions=True)
		make_gallery_item(
			project,
			status="Approved for use",
			rights_website=1,
			people_present=1,
			title="No consent",
		)
		consented = make_gallery_item(
			project,
			status="Approved for use",
			rights_website=1,
			people_present=1,
			consent_reference=customer.name,
			title="Has consent",
		)

		results = get_eligible_media(project=project.name, channel="Website")
		names = {r.name for r in results}

		self.assertIn(approved_website.name, names)
		self.assertIn(consented.name, names)
		self.assertEqual(len(results), 2)

	def test_picker_includes_disclaimer_for_artists_impressions(self):
		project = make_development_project()
		item = make_gallery_item(
			project, status="Approved for use", rights_website=1, is_artists_impression=1
		)

		results = get_eligible_media(project=project.name, channel="Website")
		result = next(r for r in results if r.name == item.name)
		self.assertEqual(result.disclaimer, "Images are artist's impressions.")
