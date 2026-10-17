from copy import deepcopy
from pathlib import Path
import unittest
import numpy as np

from sim.runner.config import load_config, validate_config
from sim.runner.contracts import ActionPlan, TraceBatch
from sim.runner.validation import paired_physical
from sim.runner.calibration import alarm_statistics

ROOT = Path(__file__).resolve().parents[1]


class ValidationTests(unittest.TestCase):
    def test_paired_same_window_subtracts_background_and_keeps_negative(self):
        def trace(values):
            return TraceBatch([7, 8], [ActionPlan()] * 2, np.array([1, 2]), np.zeros((2, 2, 1)),
                              np.array(values, float)[:, :, None], ("damage",), {}, 0)
        attack = trace([[0, 2, 6], [0, 2, 3]])
        clean = trace([[0, 1, 4], [0, 1, 4]])
        result = paired_physical(attack, clean, {"damage_weights": {"damage": 1}, "damage_semantics": {"damage": "cumulative"}}, [1, 1])
        self.assertEqual([r["excess_d_total"] for r in result["episodes"]], [1., -2.])
        self.assertEqual(result["mean_excess_d_total"], -.5)
        clean.seeds = [8, 7]
        with self.assertRaises(ValueError): paired_physical(attack, clean, {}, [1, 1])

    def test_validation_seeds_disjoint_from_search_and_calibration(self):
        config, _, _ = load_config(ROOT / "configs/runner/twotank_minmax_random.json")
        config["validation"] = {"seeds": [99999], "positive_controls": [{"name": "noop", "plan": {"segments": []}, "minimum_mean_excess_damage": 1}], "confirmation_counterfactual": True}
        validate_config(config)
        for split in config["data"]:
            broken = deepcopy(config)
            broken["validation"]["seeds"] = config["data"][split]
            with self.assertRaisesRegex(ValueError, "disjoint"): validate_config(broken)

    def test_alarm_runs_reset_at_episode_boundary_and_show_exposure(self):
        stats = alarm_statistics(np.array([[0, 1, 1], [1, 1, np.nan]], float), .5, 10)
        self.assertEqual(stats["events"], 2)
        self.assertEqual(stats["per_episode_events"], [1, 1])
        self.assertAlmostEqual(stats["hours"], 60 / 3600)
        self.assertAlmostEqual(stats["score_coverage"], 5 / 6)


if __name__ == "__main__": unittest.main()
