"""A work budget must not silently select CVODE's default or unlimited mode."""
import unittest
from sim.materialflow.finite_feed_step_budget import validate_step_budget


class WorkBudgetTests(unittest.TestCase):
    def test_default_and_unlimited_sentinels_are_rejected(self):
        for value in (0, -1, True, 20000., float("inf"), 9999, 1000001, "20000"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_step_budget(value)

    def test_explicit_bounded_resource_limit(self):
        self.assertEqual(validate_step_budget(20000), 20000)


if __name__ == "__main__":
    unittest.main()
