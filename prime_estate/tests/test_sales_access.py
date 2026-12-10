"""docs/PHASE4_PLAN.md 4a's test plan: per-project Sales Executive access."""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import sales_access
from prime_estate.tests import ensure_test_company, make_project


def _make_user(suffix: str) -> str:
	email = f"test-sales-exec-{suffix}@example.com"
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": f"Test Sales Exec {suffix}",
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
	return email


class TestSalesAccess(IntegrationTestCase):
	def setUp(self):
		ensure_test_company()
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.user = _make_user(self.suffix)

	def test_grant_creates_a_user_permission(self):
		result = sales_access.grant(self.user, [self.project.name])
		self.assertEqual(result["granted"], [self.project.name])
		self.assertTrue(
			frappe.db.exists(
				"User Permission",
				{"user": self.user, "allow": "Development Project", "for_value": self.project.name},
			)
		)

	def test_grant_is_idempotent(self):
		sales_access.grant(self.user, [self.project.name])
		result = sales_access.grant(self.user, [self.project.name])
		self.assertEqual(result["granted"], [])
		self.assertEqual(result["already_granted"], [self.project.name])

	def test_grant_rejects_a_project_that_does_not_exist(self):
		with self.assertRaises(frappe.ValidationError):
			sales_access.grant(self.user, [f"No Such Project {self.suffix}"])

	def test_revoke_removes_the_user_permission(self):
		sales_access.grant(self.user, [self.project.name])
		result = sales_access.revoke(self.user, [self.project.name])
		self.assertEqual(result["revoked"], [self.project.name])
		self.assertFalse(
			frappe.db.exists(
				"User Permission",
				{"user": self.user, "allow": "Development Project", "for_value": self.project.name},
			)
		)

	def test_revoke_a_project_never_granted_is_a_no_op(self):
		result = sales_access.revoke(self.user, [self.project.name])
		self.assertEqual(result["revoked"], [])

	def test_list_grants_filters_by_user(self):
		other_project = make_project(f"{self.suffix}-2")
		sales_access.grant(self.user, [self.project.name, other_project.name])
		grants = sales_access.list_grants(self.user)
		self.assertEqual({g["project"] for g in grants}, {self.project.name, other_project.name})

	def test_projects_for_sales_executives_is_scoped_to_the_current_user(self):
		sales_access.grant(self.user, [self.project.name])
		as_user = frappe.session.user
		try:
			frappe.set_user(self.user)
			self.assertEqual(sales_access.projects_for_sales_executives(), [self.project.name])
		finally:
			frappe.set_user(as_user)

	def test_a_user_without_development_project_write_cannot_manage_access(self):
		as_user = frappe.session.user
		try:
			frappe.set_user(self.user)
			with self.assertRaises(frappe.PermissionError):
				sales_access.grant(self.user, [self.project.name])
		finally:
			frappe.set_user(as_user)
