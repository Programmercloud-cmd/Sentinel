import unittest

from pydantic import ValidationError

from eye.benchmark_plan import BenchmarkPlan


class BenchmarkPlanTests(unittest.TestCase):
    def support(self):
        return dict(name="Queue regression", business="support", scenario=None, traffic=1,
                    support=dict(volume=2, regression=True, affected_queue="standard",
                                 resolution_probability=.3),
                    benign=False, rubric="Find lower conditional resolution in the standard queue.")

    def test_support_controls_are_private(self):
        plan = BenchmarkPlan.model_validate(self.support())
        _, _, controls, benign, _ = plan.case()
        self.assertEqual(controls["affected_queue"], "standard")
        self.assertNotIn("rubric", controls)
        self.assertFalse(benign)

    def test_reject_wrong_business(self):
        data = self.support()
        data["business"] = "marketplace"
        with self.assertRaises(ValidationError):
            BenchmarkPlan.model_validate(data)

    def test_benign_regression_conflict(self):
        data = self.support()
        data["benign"] = True
        with self.assertRaises(ValidationError):
            BenchmarkPlan.model_validate(data)

    def test_marketplace_scope_and_duration_validation(self):
        data = dict(name="Cart", business="marketplace", traffic=1, support=None,
                    scenario=dict(effect="reduce_completions", transition="cart_add",
                                  scope={}, severity=.5, duration_hours=1),
                    benign=False, rubric="Find the completion decline.")
        self.assertIn("scenarios", BenchmarkPlan.model_validate(data).case()[2])
        data["scenario"]["duration_hours"] = 2
        with self.assertRaises(ValidationError):
            BenchmarkPlan.model_validate(data)
