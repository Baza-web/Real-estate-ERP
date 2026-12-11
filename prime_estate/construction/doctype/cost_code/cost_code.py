from frappe.utils.nestedset import NestedSet


class CostCode(NestedSet):
	nsm_parent_field = "parent_cost_code"
