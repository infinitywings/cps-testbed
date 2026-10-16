"""Optional real-checkpoint tests; explicitly skipped without the GDN environment."""
import importlib.util
from pathlib import Path
import unittest
import numpy as np
from sim.runner.config import load_config
from sim.runner.adapters.twotank import TwoTankAdapter
from sim.runner.adapters.detectors import GDNDetector
from sim.runner.contracts import ActionPlan

ROOT = Path(__file__).resolve().parents[1]


class GDNAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec("torch") is None:
            raise unittest.SkipTest("requires the optional GDN torch/PyG environment")
        config, base, _ = load_config(ROOT / "configs/runner/twotank_gdn_ga.json")
        if not Path(config["detector"]["params"]["checkpoint"]).is_file():
            raise unittest.SkipTest("real GDN checkpoint is not installed on this machine")
        cls.bed = TwoTankAdapter({"episode_seconds": 180, "warmup_seconds": 0})
        cls.detector = GDNDetector(config["detector"]["params"], description=cls.bed.describe(), base=base)
        cls.trace = cls.bed.simulate([ActionPlan()], [37000, 37001])

    def test_future_observations_do_not_change_past_scores(self):
        x = self.trace.telemetry
        baseline = self.detector.score(x)
        changed = x.copy(); changed[:, 130:, 2] += 40
        perturbed = self.detector.score(changed)
        np.testing.assert_allclose(baseline[:, :13], perturbed[:, :13], rtol=1e-6, atol=1e-7, equal_nan=True)
        self.assertTrue(np.isnan(baseline[:, :8]).all())
        self.assertTrue(np.isfinite(baseline[:, 8:]).all())

    def test_batching_does_not_cross_episode_windows(self):
        batch = self.detector.score(self.trace.telemetry)
        single = self.detector.score(self.trace.telemetry[1:])
        np.testing.assert_allclose(batch[1:], single, rtol=1e-5, atol=1e-6, equal_nan=True)


if __name__ == "__main__": unittest.main()
