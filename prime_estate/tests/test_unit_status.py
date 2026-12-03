import frappe
from frappe.tests import IntegrationTestCase

from prime_estate.services import unit_status
from prime_estate.tests import ensure_test_company, make_product, make_project, make_unit


class TestUnitStatus(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_test_company()

	def setUp(self):
		self.suffix = frappe.generate_hash(length=8)
		self.project = make_project(self.suffix)
		self.product = make_product(self.project.name, self.suffix)
		self.unit = make_unit(self.project.name, self.product.name, self.suffix, status="Available")

	def test_valid_transition_updates_status(self):
		unit_status.transition(self.unit.name, "Held")
		unit_status.transition(self.unit.name, "Reserved")
		unit_status.transition(self.unit.name, "Booked")
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Booked")

	def test_illegal_transition_is_rejected_without_going_through_held(self):
		with self.assertRaises(frappe.ValidationError):
			unit_status.transition(self.unit.name, "Booked")
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_invalid_status_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			unit_status.transition(self.unit.name, "Not A Real Status")
		# ...and the unit must be left untouched.
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_transition_recomputes_parent_totals(self):
		self.product.reload()
		self.assertEqual(self.product.available_units, 1)

		unit_status.transition(self.unit.name, "Held")

		self.product.reload()
		self.assertEqual(self.product.available_units, 0)

	def test_hold_sets_and_clears_hold_fields(self):
		unit_status.transition(self.unit.name, "Held", hold_reason="Site visit follow-up")
		held = frappe.db.get_value(
			"Property Unit", self.unit.name, ["held_by", "hold_expiry", "hold_reason"], as_dict=True
		)
		self.assertEqual(held.held_by, frappe.session.user)
		self.assertIsNotNone(held.hold_expiry)
		self.assertEqual(held.hold_reason, "Site visit follow-up")

		unit_status.transition(self.unit.name, "Available")
		cleared = frappe.db.get_value(
			"Property Unit", self.unit.name, ["held_by", "hold_expiry", "hold_reason"], as_dict=True
		)
		self.assertIsNone(cleared.held_by)
		self.assertIsNone(cleared.hold_expiry)
		self.assertIsNone(cleared.hold_reason)

	def test_transition_writes_an_insert_only_unit_status_log(self):
		unit_status.transition(self.unit.name, "Held", hold_reason="Testing the log")
		logs = frappe.get_all(
			"Unit Status Log",
			filters={"unit": self.unit.name},
			fields=["old_status", "new_status"],
		)
		self.assertEqual(len(logs), 1)
		self.assertEqual(logs[0].old_status, "Available")
		self.assertEqual(logs[0].new_status, "Held")

		log_name = frappe.get_all("Unit Status Log", filters={"unit": self.unit.name}, pluck="name")[0]
		log = frappe.get_doc("Unit Status Log", log_name)
		with self.assertRaises(frappe.ValidationError):
			log.new_status = "Booked"
			log.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			log.delete(ignore_permissions=True)

	def test_advance_to_walks_every_hop_to_the_target(self):
		# A real, existing document as the reference -- Unit Status Log's
		# reference_name is a Dynamic Link and validates it exists.
		unit_status.advance_to(self.unit.name, "Agreement Signed", "Property Unit", self.unit.name)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Agreement Signed")

		logs = frappe.get_all(
			"Unit Status Log",
			filters={"unit": self.unit.name, "reference_doctype": "Property Unit"},
			fields=["old_status", "new_status"],
			order_by="creation",
		)
		self.assertEqual(
			[(log.old_status, log.new_status) for log in logs],
			[
				("Available", "Held"),
				("Held", "Reserved"),
				("Reserved", "Booked"),
				("Booked", "Agreement Signed"),
			],
		)

	def test_advance_to_rejects_a_unit_already_past_the_target(self):
		unit_status.advance_to(self.unit.name, "Booked", "Property Unit", self.unit.name)
		with self.assertRaises(frappe.ValidationError):
			unit_status.advance_to(self.unit.name, "Reserved", "Property Unit", self.unit.name)

	def test_release_to_available_detours_through_cancelled_once_reserved(self):
		unit_status.advance_to(self.unit.name, "Reserved", "Property Unit", self.unit.name)
		unit_status.release_to_available(self.unit.name, "Property Unit", self.unit.name)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_release_to_available_leaves_an_untouched_unit_alone(self):
		unit_status.release_to_available(self.unit.name, "Property Unit", self.unit.name)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_expire_holds_releases_past_expiry(self):
		unit_status.transition(self.unit.name, "Held", hold_minutes=15)
		# Simulate the hold having expired already.
		frappe.db.set_value(
			"Property Unit",
			self.unit.name,
			"hold_expiry",
			frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=-1),
		)

		unit_status.expire_holds()

		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")
		self.assertIsNone(frappe.db.get_value("Property Unit", self.unit.name, "held_by"))
