"""docs/PHASE2_PLAN.md 2f's test plan: Lead Source Mapping routing."""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import lead_routing
from prime_estate.tests import ensure_test_company, make_project


def _make_mapping(suffix: str, **kwargs):
	doc = frappe.new_doc("Lead Source Mapping")
	doc.lead_source = f"Test Source {suffix}"
	doc.default_agent = "Administrator"
	doc.update(kwargs)
	doc.insert(ignore_permissions=True)
	return doc


class TestResolveAgent(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)

	def test_returns_the_mapped_agent_for_an_active_source(self):
		mapping = _make_mapping(self.suffix)
		self.assertEqual(lead_routing.resolve_agent(mapping.name), "Administrator")

	def test_returns_none_for_an_unmapped_source(self):
		self.assertIsNone(lead_routing.resolve_agent(f"No Such Source {self.suffix}"))

	def test_returns_none_for_an_inactive_source(self):
		mapping = _make_mapping(self.suffix, active=0)
		self.assertIsNone(lead_routing.resolve_agent(mapping.name))

	def test_returns_none_for_no_source_given(self):
		self.assertIsNone(lead_routing.resolve_agent(None))
		self.assertIsNone(lead_routing.resolve_agent(""))


class TestSiteVisitLeadSource(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)

	def test_site_visit_accepts_a_lead_source_link(self):
		mapping = _make_mapping(self.suffix)
		visit = frappe.get_doc(
			{
				"doctype": "Site Visit",
				"prospect_name": f"Test Prospect {self.suffix}",
				"project": self.project.name,
				"lead_source": mapping.name,
				"scheduled_on": frappe.utils.now_datetime(),
			}
		)
		visit.insert(ignore_permissions=True)
		self.assertEqual(visit.lead_source, mapping.name)
