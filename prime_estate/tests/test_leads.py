"""Phase 9a: tests for the public enquiry-form endpoint (services/leads.py)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, getdate, nowdate

from prime_estate.services.leads import submit_enquiry
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestLeads(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.project = make_project(frappe.generate_hash(length=8), published=1)

	def test_rejects_unpublished_project(self):
		unpublished = make_project(frappe.generate_hash(length=8), published=0)
		with self.assertRaises(frappe.DoesNotExistError):
			submit_enquiry(
				project=unpublished.name,
				prospect_name="Jane Doe",
				phone="0771234567",
			)

	def test_rejects_nonexistent_project(self):
		with self.assertRaises(frappe.DoesNotExistError):
			submit_enquiry(
				project="does-not-exist-" + frappe.generate_hash(length=8),
				prospect_name="Jane Doe",
				phone="0771234567",
			)

	def test_rejects_missing_name_or_phone(self):
		with self.assertRaises(frappe.ValidationError):
			submit_enquiry(project=self.project.name, prospect_name="", phone="0771234567")
		with self.assertRaises(frappe.ValidationError):
			submit_enquiry(project=self.project.name, prospect_name="Jane Doe", phone="")

	def test_creates_site_visit_with_given_details(self):
		result = submit_enquiry(
			project=self.project.name,
			prospect_name="  Jane Doe  ",
			phone=" 0771234567 ",
			email="jane@example.com",
			message="Interested in a 2-bedroom unit.",
		)
		self.assertEqual(result, {"ok": True})

		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "prospect_name": "Jane Doe"}
		)
		self.assertEqual(visit.phone, "0771234567")
		self.assertEqual(visit.email, "jane@example.com")
		self.assertEqual(visit.feedback, "Interested in a 2-bedroom unit.")

	def test_defaults_scheduled_on_a_few_days_out_when_no_preferred_date(self):
		submit_enquiry(project=self.project.name, prospect_name="No Date Guest", phone="0770000000")
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "prospect_name": "No Date Guest"}
		)
		self.assertEqual(getdate(visit.scheduled_on), getdate(add_days(nowdate(), 3)))

	def test_uses_preferred_date_at_ten_am(self):
		preferred = add_days(nowdate(), 10)
		submit_enquiry(
			project=self.project.name,
			prospect_name="Dated Guest",
			phone="0770000001",
			preferred_date=preferred,
		)
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "prospect_name": "Dated Guest"}
		)
		self.assertEqual(visit.scheduled_on, get_datetime(f"{getdate(preferred)} 10:00:00"))

	def test_sets_website_lead_source_only_when_mapping_exists(self):
		if not frappe.db.exists("Lead Source Mapping", "Website"):
			frappe.get_doc(
				{
					"doctype": "Lead Source Mapping",
					"lead_source": "Website",
					"active": 1,
					"default_agent": "Administrator",
				}
			).insert(ignore_permissions=True)

		submit_enquiry(project=self.project.name, prospect_name="Source Guest", phone="0770000002")
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "prospect_name": "Source Guest"}
		)
		self.assertEqual(visit.lead_source, "Website")

	def test_attaches_a_unit_belonging_to_the_project(self):
		suffix = frappe.generate_hash(length=8)
		product = make_product(self.project.name, suffix)
		unit = make_unit(self.project.name, product.name, suffix)

		submit_enquiry(
			project=self.project.name,
			prospect_name="Unit Guest",
			phone="0770000004",
			unit_code=unit.unit_code,
		)
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "phone": "0770000004"}
		)
		self.assertEqual(visit.unit, unit.name)

	def test_ignores_a_unit_from_a_different_project(self):
		suffix = frappe.generate_hash(length=8)
		other_project = make_project(frappe.generate_hash(length=8), published=1)
		product = make_product(other_project.name, suffix)
		unit = make_unit(other_project.name, product.name, suffix)

		submit_enquiry(
			project=self.project.name,
			prospect_name="Mismatched Unit Guest",
			phone="0770000005",
			unit_code=unit.unit_code,
		)
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "phone": "0770000005"}
		)
		self.assertIsNone(visit.unit)

	def test_ignores_a_nonexistent_unit_code(self):
		submit_enquiry(
			project=self.project.name,
			prospect_name="Bad Unit Guest",
			phone="0770000006",
			unit_code="does-not-exist",
		)
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "phone": "0770000006"}
		)
		self.assertIsNone(visit.unit)

	def test_truncates_overlong_input(self):
		long_name = "N" * 500
		long_message = "M" * 3000
		submit_enquiry(
			project=self.project.name,
			prospect_name=long_name,
			phone="0770000003",
			message=long_message,
		)
		visit = frappe.get_last_doc(
			"Site Visit", filters={"project": self.project.name, "phone": "0770000003"}
		)
		self.assertEqual(len(visit.prospect_name), 140)
		self.assertEqual(len(visit.feedback), 2000)
