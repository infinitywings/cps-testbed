"""Reader revision RQ-HFIX: the H-fix protection rules in the shared row-wise protection check, on scripted rows (no plant)."""
import unittest

from setup.audit_native_driven_trip import hysteresis_release
from setup.audit_native_line_readback import hfix_latches, transfer_checks

Q = 'line[1].'
COMMANDS = ['water_inlet', 'stock_inlet', 'recirculate', 'to_reactor', 'to_buffer', 'to_receiver']
SPEC = {'receipt': {f'line1_{n}': f'applied[{k}]' for k, n in enumerate(COMMANDS, 1)}}


def row(t, mix1, mix2, inlet_high, effective, applied=1.):
    r = {'time': t, **{f'applied[{k}]': applied for k in range(1, 7)}}
    levels = {'mix1': mix1, 'mix2': mix2, 'reactor': .3, 'buffer': .3, 'receiver': .3}
    r.update({Q + n + '.level': v for n, v in levels.items()})
    r.update({Q + 'inletHigh': inlet_high, Q + 'recirculationLow': mix1 < .015, Q + 'reactorHigh': False, Q + 'bufferHigh': False,
              Q + 'receiverHigh': False, Q + 'temperatureHigh': False, Q + 'recirculation.dischargeCheck.m_flow': 0.})
    for n in ['toReactor', 'toBuffer', 'toReceiver']:
        r.update({Q + n + '.transferredMass': 0., Q + n + '.transferredTracer': 0.})
    r.update({Q + f'effective[{j}]': v for j, v in enumerate(effective, 1)})
    return r


def hfix_effective(inlet_high, mix_low, recirculation_low):
    """The SLT-HFIX plant's effective commands with every command applied at 1."""
    return [0. if inlet_high else 1., 0. if inlet_high else 1., 0. if inlet_high or recirculation_low else 1., 0. if mix_low else 1., 1., 1.]


class HFixLatchTest(unittest.TestCase):
    def test_mix_low_latch_sets_below_trip_and_releases_above_release(self):
        combined = [.06, .03, .016, .014, .010, .020, .035, .039, .041, .05]
        rows = [{'time': k * .1, Q + 'mix1.level': c, Q + 'mix2.level': c} for k, c in enumerate(combined)]
        self.assertEqual(hfix_latches(rows, [1])[Q + 'mixLow'], [False, False, False, True, True, True, True, True, False, False])

    def test_mix_low_on_combined_level_not_mix2(self):
        rows = [{'time': 0., Q + 'mix1.level': .05, Q + 'mix2.level': .05},
                {'time': .1, Q + 'mix1.level': .02, Q + 'mix2.level': .012}]  # mix2 alone below 0.015, combined 0.016
        self.assertEqual(hfix_latches(rows, [1])[Q + 'mixLow'], [False, False])

    def test_condition_true_at_t0_does_not_fire(self):
        rows = [{'time': k * .1, Q + 'mix1.level': .01, Q + 'mix2.level': .01} for k in range(3)]
        self.assertEqual(hfix_latches(rows, [1])[Q + 'mixLow'], [False, False, False])

    def test_inlet_high_hysteresis(self):
        mix1 = [.70, .84, .86, .83, .81, .79, .82]
        rows = [{'time': k * .1, Q + 'mix1.level': m, Q + 'mix2.level': .5} for k, m in enumerate(mix1)]
        self.assertEqual(hfix_latches(rows, [1])[Q + 'inletHigh'], [False, False, True, True, True, False, False])


class HFixTransferChecksTest(unittest.TestCase):
    def scripted(self):
        """Mix1 fills past 0.85 m, falls back into the hysteresis band, then the pair drains to the mix-low latch."""
        mix = [(.70, .70), (.86, .80), (.83, .79), (.79, .79), (.30, .30), (.02, .012), (.012, .012), (.03, .03), (.05, .05)]
        inlet = [False, True, True, False, False, False, False, False, False]
        mix_low = [False, False, False, False, False, False, True, True, False]
        return [row(k * .1, a, b, h, hfix_effective(h, m, a < .015)) for k, ((a, b), h, m) in enumerate(zip(mix, inlet, mix_low))]

    def test_hfix_rules_pass_on_hfix_rows(self):
        result = transfer_checks(self.scripted(), SPEC, [1], hfix=True)
        self.assertEqual(result['protection_violation_count'], 0, result['protection_violations'])

    def test_old_rules_flag_the_same_rows(self):
        violations = transfer_checks(self.scripted(), SPEC, [1])['protection_violations']
        self.assertIn({'time_s': .2, 'switch': Q + 'inletHigh', 'reported': True, 'from_level': False}, violations)
        self.assertTrue(any(v.get('effective') == 4 for v in violations))  # mix2 < 0.015 at 0.5 s while the combined latch is open

    def test_hfix_rules_flag_an_unlatched_reopening(self):
        rows = self.scripted()
        rows[7][Q + 'effective[4]'] = 1.  # reopened inside the 0.015..0.040 band
        violations = transfer_checks(rows, SPEC, [1], hfix=True)['protection_violations']
        self.assertEqual(violations, [{'time_s': rows[7]['time'], 'effective': 4, 'reported': 1., 'expected': 0.}])


class HysteresisReleaseTest(unittest.TestCase):
    """Reader revision RQ-HFIX v2: a latched switch releasing itself at its declared level is not chatter."""
    def r(self, t, mix1, mix2, inlet_high=False):
        return {'time': t, Q + 'mix1.level': mix1, Q + 'mix2.level': mix2, Q + 'inletHigh': inlet_high}

    def test_inlet_high_release_below_080_after_hold(self):
        self.assertTrue(hysteresis_release('inletHigh', self.r(104.3, .68, .8504, True), self.r(118.0, .733, .7999)))

    def test_inlet_high_open_above_080_is_chatter(self):
        self.assertFalse(hysteresis_release('inletHigh', self.r(104.3, .68, .8504, True), self.r(118.0, .733, .8001)))

    def test_short_hold_is_chatter(self):
        self.assertFalse(hysteresis_release('inletHigh', self.r(100., .7, .85, True), self.r(101.5, .7, .79)))

    def test_mix_low_release_above_combined_040(self):
        self.assertTrue(hysteresis_release('mixLow', self.r(10., .01, .01), self.r(20., .05, .035)))
        self.assertFalse(hysteresis_release('mixLow', self.r(10., .01, .01), self.r(20., .04, .035)))

    def test_other_switches_never_release_themselves(self):
        self.assertFalse(hysteresis_release('reactorHigh', self.r(0., .5, .5), self.r(50., .5, .5)))


if __name__ == '__main__':
    unittest.main()
