"""Section 4.2's explicit acceptance test: 50 concurrent hold requests on the
same unit -> exactly 1 succeeds.

This is the one test in the suite that needs real cross-connection DB
behaviour (a `SELECT ... FOR UPDATE` actually blocking a *different*
connection), so it cannot run inside IntegrationTestCase's single shared,
never-committed transaction the way every other test here does -- a second
connection cannot see a row that a still-open, uncommitted transaction
inserted. Instead this test commits its own fixture for real (so the worker
threads' own connections can see it), runs 50 real threads each with their
own frappe.connect(), and cleans up afterwards itself rather than relying on
IntegrationTestCase's class-level rollback. Kept in its own file/class so
that commit can't leak any other test's uncommitted fixtures.
"""

import threading

import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import unit_status
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestUnitStatusConcurrency(IntegrationTestCase):
	def test_fifty_concurrent_holds_exactly_one_succeeds(self):
		ensure_test_company()
		suffix = frappe.generate_hash(length=8)
		project = make_project(suffix)
		product = make_product(project.name, suffix)
		unit = make_unit(project.name, product.name, suffix, status="Available")

		site = frappe.local.site
		user = frappe.session.user
		# Make the fixture visible to the worker threads' own connections --
		# see the module docstring for why this test can't rely on the usual
		# rollback-only isolation.
		frappe.db.commit()

		def _cleanup():
			frappe.db.delete("Unit Status Log", {"unit": unit.name})
			frappe.delete_doc("Property Unit", unit.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Project Product", product.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Development Project", project.name, force=True, ignore_permissions=True)
			frappe.db.commit()

		self.addCleanup(_cleanup)

		successes = []
		failures = []
		results_lock = threading.Lock()

		def worker():
			frappe.init(site=site, force=True)
			frappe.connect()
			frappe.set_user(user)
			try:
				unit_status.transition(unit.name, "Held", hold_reason="concurrency test")
				frappe.db.commit()
				with results_lock:
					successes.append(True)
			except Exception as e:
				frappe.db.rollback()
				with results_lock:
					failures.append(e)
			finally:
				frappe.destroy()

		threads = [threading.Thread(target=worker) for _ in range(50)]
		for t in threads:
			t.start()
		for t in threads:
			t.join()

		self.assertEqual(len(successes), 1, f"expected exactly 1 success, got {len(successes)}")
		self.assertEqual(len(failures), 49, f"expected exactly 49 failures, got {len(failures)}")
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Held")
		self.assertEqual(frappe.db.count("Unit Status Log", {"unit": unit.name}), 1)
