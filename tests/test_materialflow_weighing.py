import unittest
from dataclasses import replace
from sim.materialflow.weighing import WeighControl,WeighReading


class WeighingTests(unittest.TestCase):
    def test_loose_but_present_lid_can_pass_a_weight_precheck(self):
        # No bond/closure truth is exposed by this instrument contract.
        c=WeighControl(1.126,.02,.5)
        r=WeighReading('A0',True,True,1.132,True)
        for tick in range(60,360,60):self.assertFalse(c.step(tick,r))
        self.assertTrue(c.step(360,r));self.assertTrue(c.claims['A0']['precheck_ok'])

    def test_loss_of_stationary_indication_restarts_the_settle_window(self):
        c=WeighControl(1.126,.02,.5);r=WeighReading('A0',True,True,1.132,True)
        c.step(60,r);c.step(120,r);c.step(180,replace(r,stopped=False))
        for tick in range(240,540,60):self.assertFalse(c.step(tick,r))
        self.assertTrue(c.step(540,r))

    def test_missing_lid_and_bad_weight_remain_flagged_with_a_real_destination(self):
        c=WeighControl(1.126,.02,.1);r=WeighReading('A0',True,True,.112,False)
        self.assertFalse(c.step(60,r));self.assertTrue(c.step(120,r))
        self.assertFalse(c.claims['A0']['precheck_ok'])
        self.assertFalse(c.claims['A0']['reported_lid_present'])

    def test_stale_or_nonfinite_measurements_are_rejected(self):
        c=WeighControl(1.126,.02,.5);r=WeighReading('A0',True,True,1.132,True)
        c.step(60,r)
        with self.assertRaises(ValueError):c.step(60,r)
        with self.assertRaises(ValueError):c.step(120,replace(r,gross_kg=float('nan')))


if __name__=='__main__':unittest.main()
