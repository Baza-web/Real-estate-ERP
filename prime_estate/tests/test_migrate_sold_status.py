"""migrate_sold_status_to_agreement_signed.execute() calls frappe.db.commit()
itself (same as every other data-migration patch in this app -- a patch is
expected to leave its changes durably committed, not rolled back), so this
test can't rely on IntegrationTestCase's usual rollback-only isolation. Kept
in its own file/class, committing its own fixture and cleaning up
afterwards itself, for the same reason as test_unit_status_concurrency.py.
"""

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.patches.v1_0.migrate_sold_status_to_agreement_signed import execute as migrate_sold_status
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestMigrateSoldStatus(IntegrationTestCase):
	def test_legacy_sold_units_become_agreement_signed_with_a_logged_transition(self):
		ensure_test_company()
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		unit = make_unit(project.name, product.name, suffix)

		# Simulate a unit written before Phase 1 removed "Sold" from the
		# Select options -- bypassing validate() the same way the real data
		# on disk predates the code that would reject it.
		frappe.db.set_value("Property Unit", unit.name, "status", "Sold")
		frappe.db.commit()

		def _cleanup():
			frappe.db.delete("Unit Status Log", {"unit": unit.name})
			frappe.delete_doc("Property Unit", unit.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Project Product", product.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Development Project", project.name, force=True, ignore_permissions=True)
			frappe.db.commit()

		self.addCleanup(_cleanup)

		migrate_sold_status()

		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Agreement Signed")
		self.assertTrue(
			frappe.db.exists(
				"Unit Status Log",
				{"unit": unit.name, "old_status": "Sold", "new_status": "Agreement Signed"},
			)
		)

	def test_is_a_no_op_when_nothing_is_sold(self):
		self.assertEqual(frappe.db.count("Property Unit", {"status": "Sold"}), 0)
		migrate_sold_status()
		self.assertEqual(frappe.db.count("Property Unit", {"status": "Sold"}), 0)
