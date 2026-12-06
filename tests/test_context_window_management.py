import unittest

from fsa.context_window_management import ContextItem, plan_context


class ContextWindowManagementTests(unittest.TestCase):
    def test_required_items_preserved_and_optional_priority_ordered(self):
        result = plan_context([
            ContextItem("later", 4, 5),
            ContextItem("critical", 3, 99, required=True, category="approval"),
            ContextItem("first", 3, 1),
        ], declared_capacity=10, reserved_output=2, fixed_overhead=1)
        self.assertEqual(result["status"], "planned")
        self.assertEqual(result["selected_ids"], ["critical", "first"])
        self.assertEqual(result["omitted"][0]["item_id"], "later")
        self.assertEqual(result["loss_report"]["omitted_ids"], ["later"])

    def test_required_overflow_is_reported_not_dropped(self):
        result = plan_context([
            ContextItem("approval", 8, 0, required=True),
            ContextItem("constraint", 5, 0, required=True),
        ], declared_capacity=10, reserved_output=3)
        self.assertEqual(result["status"], "over_budget")
        self.assertEqual(result["selected_ids"], ["approval", "constraint"])
        self.assertEqual(result["omitted"], [])

    def test_duplicate_ids_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            plan_context([ContextItem("x", 1, 1), ContextItem("x", 2, 2)],
                         declared_capacity=5, reserved_output=1)

    def test_boolean_and_negative_budgets_rejected(self):
        for value in (True, -1):
            with self.assertRaises(ValueError):
                plan_context([], declared_capacity=value, reserved_output=0)

    def test_output_is_deterministic(self):
        items = [ContextItem("z", 2, 1), ContextItem("a", 2, 1)]
        a = plan_context(items, declared_capacity=5, reserved_output=1)
        b = plan_context(reversed(items), declared_capacity=5, reserved_output=1)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
