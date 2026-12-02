"""Status machine, atomic holds, audit log and structure (Phase 1)."""

from concurrent.futures import ThreadPoolExecutor

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from prime_estate.services import unit_status
from prime_estate.services.unit_status import UnitNotAvailableError, transition
from prime_estate.tests.utils import make_product, make_project, make_unit, make_user, purge_units

PROJECT = "_Test Status Project"


class TestUnitStatus(IntegrationTestCase):
	def setUp(self):
		make_project(PROJECT)
		purge_units(PROJECT)
		self.product = make_product(PROJECT, "2BR", "2 Bedroom", bedrooms=2).name
		self.agent = make_user("_test_agent@example.com", ["Sales Agent"])
		self.agent2 = make_user("_test_agent2@example.com", ["Sales Agent"])
		self.manager = make_user("_test_sales_mgr@example.com", ["Sales Manager"])
		self.creative = make_user("_test_creative@example.com", ["Creative"])

	def tearDown(self):
		frappe.set_user("Administrator")

	def unit(self, code, **kw):
		return make_unit(code, PROJECT, self.product, 30_000_000, **kw)

	def status(self, name):
		return frappe.db.get_value("Property Unit", name, "status")

	# ------------------------------------------------------------ direct edits are rejected
	def test_status_cannot_be_edited_directly(self):
		u = self.unit("_T-ST-1")
		u.status = "Booked"
		with self.assertRaises(frappe.PermissionError):
			u.save()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Property Unit",
					"unit_code": "_T-ST-1b",
					"project": PROJECT,
					"product": self.product,
					"status": "Booked",
				}
			).insert()
		self.assertTrue(frappe.get_meta("Property Unit").get_field("status").read_only)

	def test_full_sale_path_writes_one_log_row_per_step(self):
		u = self.unit("_T-ST-2")
		for action in ("hold", "reserve", "book", "sign_agreement", "register", "hand_over"):
			transition(u.name, action)
		self.assertEqual(self.status(u.name), "Handed Over")
		logs = frappe.get_all(
			"Unit Status Log",
			filters={"unit": u.name},
			fields=["action", "from_status", "to_status"],
			order_by="logged_at asc, creation asc",
		)
		self.assertEqual(
			[l.action for l in logs], ["hold", "reserve", "book", "sign_agreement", "register", "hand_over"]
		)
		self.assertEqual((logs[0].from_status, logs[0].to_status), ("Available", "Held"))
		self.assertEqual(frappe.db.get_value("Unit Hold", {"unit": u.name}, "status"), "Converted")

	def test_invalid_moves_and_missing_reasons(self):
		u = self.unit("_T-ST-3")
		with self.assertRaises(UnitNotAvailableError):
			transition(u.name, "book")  # Available → Booked is not allowed
		with self.assertRaises(frappe.ValidationError):
			transition(u.name, "block")  # reason required
		transition(u.name, "block", reason="Show unit")
		with self.assertRaises(UnitNotAvailableError):
			transition(u.name, "hold")
		transition(u.name, "unblock")
		transition(u.name, "reserve")
		transition(u.name, "cancel", reason="Customer withdrew")
		self.assertEqual(self.status(u.name), "Cancelled")
		transition(u.name, "reopen", reason="Back on sale")
		self.assertEqual(self.status(u.name), "Available")

	# ------------------------------------------------------------ roles
	def test_agent_can_hold_but_not_block_or_book(self):
		u = self.unit("_T-ST-4")
		frappe.set_user(self.agent)
		with self.assertRaises(frappe.PermissionError):
			transition(u.name, "block", reason="x")
		transition(u.name, "hold", held_for="Mr Perera")
		with self.assertRaises(frappe.PermissionError):
			transition(u.name, "book")
		self.assertEqual({a["action"] for a in unit_status.allowed_actions(u.name)}, {"release", "reserve"})

	def test_only_owner_or_manager_releases_a_hold(self):
		u = self.unit("_T-ST-5")
		frappe.set_user(self.agent)
		transition(u.name, "hold")
		frappe.set_user(self.agent2)
		with self.assertRaises(frappe.PermissionError):
			transition(u.name, "release")
		with self.assertRaises(frappe.PermissionError):
			transition(u.name, "reserve")
		self.assertEqual(unit_status.allowed_actions(u.name), [])
		frappe.set_user(self.manager)
		transition(u.name, "release", reason="Agent on leave")
		self.assertEqual(self.status(u.name), "Available")
		self.assertEqual(frappe.db.get_value("Unit Hold", {"unit": u.name}, "status"), "Released")

	def test_creative_cannot_change_any_status(self):
		u = self.unit("_T-ST-6")
		frappe.set_user(self.creative)
		for action in ("hold", "reserve", "block"):
			with self.assertRaises(frappe.PermissionError):
				transition(u.name, action, reason="x")
		self.assertEqual(unit_status.allowed_actions(u.name), [])

	def test_agent_hold_limit(self):
		frappe.db.set_single_value("Estate Settings", "max_active_holds_per_user", 2)
		frappe.clear_document_cache("Estate Settings", "Estate Settings")
		units = [self.unit(f"_T-ST-L{i}") for i in range(3)]
		frappe.set_user(self.agent)
		transition(units[0].name, "hold")
		transition(units[1].name, "hold")
		with self.assertRaises(frappe.ValidationError):
			transition(units[2].name, "hold")

	# ------------------------------------------------------------ holds expire
	def test_hold_expiry_returns_unit_to_available(self):
		u = self.unit("_T-ST-7")
		transition(u.name, "hold")
		hold = frappe.db.get_value("Unit Hold", {"unit": u.name, "status": "Active"}, "name")
		self.assertGreater(
			frappe.db.get_value("Unit Hold", hold, "expires_at"), add_to_date(now_datetime(), hours=47)
		)
		frappe.db.set_value("Unit Hold", hold, "expires_at", add_to_date(now_datetime(), hours=-1))
		unit_status.expire_holds()
		self.assertEqual(self.status(u.name), "Available")
		self.assertEqual(frappe.db.get_value("Unit Hold", hold, "status"), "Expired")
		self.assertEqual(
			frappe.get_all(
				"Unit Status Log",
				filters={"unit": u.name},
				pluck="action",
				order_by="logged_at asc, creation asc",
			),
			["hold", "expire"],
		)

	# ------------------------------------------------------------ audit trail is insert-only
	def test_log_and_holds_cannot_be_edited_or_deleted(self):
		u = self.unit("_T-ST-8")
		transition(u.name, "hold")
		log = frappe.get_doc("Unit Status Log", {"unit": u.name})
		log.reason = "rewritten"
		with self.assertRaises(frappe.PermissionError):
			log.save()
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Unit Status Log", log.name, force=True)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Unit Hold", frappe.db.get_value("Unit Hold", {"unit": u.name}), force=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("Property Unit", u.name)  # units with history can't be deleted
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Unit Hold", "unit": u.name, "status": "Active"}).insert()
		for role in ("Sales Manager", "Director", "System Manager"):
			perms = [p for p in frappe.get_meta("Unit Status Log").permissions if p.role == role]
			self.assertTrue(perms and not any(p.write or p.create or p.delete for p in perms), role)

	# ------------------------------------------------------------ structure
	def test_buildings_and_floors(self):
		u = self.unit("_T-ST-9", building="Tower Z", floor=7)
		self.assertEqual((u.building_name, u.floor), ("Tower Z", 7))
		self.assertEqual(u.building, f"{PROJECT}-Tower Z")
		other = make_project("_Test Status Other")
		from prime_estate.services.structure import ensure_building

		u.building = ensure_building(other.name, "Tower Q")
		u.floor_ref = None
		with self.assertRaises(frappe.ValidationError):
			u.save()


class TestHoldConcurrency(IntegrationTestCase):
	def test_fifty_parallel_holds_one_winner(self):
		project = make_project("_Test Race Project")
		product = make_product(project.name, "1BR").name
		code = "_T-RACE-1"
		if frappe.db.exists("Property Unit", code):
			unit_status.purge_unit(code)
		make_unit(code, project.name, product, 20_000_000)
		frappe.db.commit()  # other connections must see the unit
		site, sites_path = frappe.local.site, frappe.local.sites_path

		def attempt(i):
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			try:
				frappe.set_user("Administrator")
				transition(code, "hold", held_for=f"buyer {i}")
				frappe.db.commit()
				return "won"
			except UnitNotAvailableError:
				frappe.db.rollback()
				return "lost"
			except Exception as e:
				frappe.db.rollback()
				return f"error: {e!r}"
			finally:
				frappe.destroy()

		try:
			with ThreadPoolExecutor(max_workers=50) as pool:
				results = list(pool.map(attempt, range(50)))
			frappe.db.rollback()  # fresh snapshot for this connection
			self.assertEqual(results.count("won"), 1, results)
			self.assertEqual(results.count("lost"), 49, results)
			self.assertEqual(frappe.db.count("Unit Hold", {"unit": code, "status": "Active"}), 1)
			self.assertEqual(frappe.db.count("Unit Status Log", {"unit": code}), 1)
			self.assertEqual(frappe.db.get_value("Property Unit", code, "status"), "Held")
		finally:
			unit_status.purge_unit(code)
			frappe.db.commit()
