import unittest
import numpy as np
from setup.factory_recovery_analysis import post_impact_recovery


class PostImpactRecovery(unittest.TestCase):
    def series(self,gap):
        # Nondecreasing, nonnegative cumulative shipments with a specified gap.
        clean=np.arange(len(gap),dtype=float)*20
        return clean-gap,clean

    def test_delayed_impact_cannot_recover_before_it_begins(self):
        gap=np.zeros(401);gap[150:]=5
        r=post_impact_recovery(*self.series(gap),20,40)
        self.assertEqual(r['first_impact_s'],150)
        self.assertIsNone(r['first_post_impact_dwell_s'])
        self.assertTrue(r['terminal_recovery_censored'])

    def test_no_impact_is_not_counted_as_successful_recovery(self):
        r=post_impact_recovery(*self.series(np.zeros(401)),20,40)
        self.assertFalse(r['impact_observed'])
        self.assertIsNone(r['terminal_recovery_censored'])

    def test_recovery_and_later_relapse_are_distinct(self):
        gap=np.zeros(401);gap[150:200]=5
        r=post_impact_recovery(*self.series(gap),20,40)
        self.assertEqual(r['first_post_impact_dwell_s'],260)
        self.assertEqual(r['terminal_dwell_s'],260)
        self.assertFalse(r['reopened_after_first_dwell'])
        gap[300:]=2
        r=post_impact_recovery(*self.series(gap),20,40)
        self.assertEqual(r['first_post_impact_dwell_s'],260)
        self.assertTrue(r['reopened_after_first_dwell'])
        self.assertIsNone(r['terminal_dwell_s'])

    def test_post_removal_dwell_and_horizon_boundary(self):
        gap=np.zeros(261);gap[30:50]=1
        r=post_impact_recovery(*self.series(gap),20,200)
        self.assertIsNone(r['terminal_dwell_s'])
        gap=np.r_[gap,0.]
        r=post_impact_recovery(*self.series(gap),20,200)
        self.assertEqual(r['terminal_dwell_s'],261)


if __name__=='__main__':unittest.main()
