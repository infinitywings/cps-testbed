import unittest
import numpy as np
from setup.factory_calibration_policy import envelope_calibrate,installed_calibrator


class EnvelopeCalibration(unittest.TestCase):
    def test_finite_upper_envelope_keeps_scores_and_acceptance_budget(self):
        x=np.array([[np.nan,1.,3.],[np.nan,2.,4.]])
        before=x.copy();r=envelope_calibrate(x,10,.25,.05)
        self.assertEqual(r['threshold'],4.)
        self.assertEqual(r['observed']['events'],0)
        self.assertEqual(r['alarm_runs_per_hour_budget'],.25)
        self.assertEqual(r['max_alarm_fraction'],.05)
        self.assertTrue(np.array_equal(x,before,equal_nan=True))

    def test_invalid_episode_or_infinite_score_is_not_a_permissive_threshold(self):
        for x in (np.array([[np.nan,np.nan]]),np.array([[1.,np.inf]])):
            with self.assertRaises(ValueError):envelope_calibrate(x,10,.25,.05)

    def test_both_actual_call_sites_are_bound_and_restored_on_failure(self):
        from setup import run_factory_comparison_v2 as suite
        from sim.runner import engine
        old=suite.calibrate,engine.calibrate
        with self.assertRaisesRegex(RuntimeError,'fixture'):
            with installed_calibrator():
                self.assertIs(suite.calibrate,envelope_calibrate)
                self.assertIs(engine.calibrate,envelope_calibrate)
                raise RuntimeError('fixture')
        self.assertEqual((suite.calibrate,engine.calibrate),old)


if __name__=='__main__':unittest.main()
