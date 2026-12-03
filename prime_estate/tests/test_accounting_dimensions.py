import frappe
from frappe.tests import IntegrationTestCase


class TestAccountingDimensions(IntegrationTestCase):
	def test_property_unit_and_building_are_registered_as_accounting_dimensions(self):
		# Phase 1 scaffolding only: this patch registers the dimension so
		# Phase 2's GL posting has somewhere to put property_unit/building on
		# every accounting doctype. Custom Field creation itself happens in a
		# background job queued by AccountingDimension.on_update() -- whether
		# that job has run yet is an environment/worker concern, not
		# something this app's code controls, so it isn't asserted here.
		for document_type in ("Property Unit", "Building"):
			self.assertTrue(
				frappe.db.exists("Accounting Dimension", {"document_type": document_type}),
				f"Expected an Accounting Dimension for {document_type}",
			)
