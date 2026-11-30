"""Plan H-fix driver programs: stage order and commands, on scripted public rows (no plant)."""
import unittest

from sim.materialflow.trip_driver import HFIX_CHARGE_KG, HFIX_RECIRC_S, MIX_HEEL_KG, TripDriver

Q = 'line[1].'


def row(mix, reactor=1., buffer=1., receiver=1.):
    return {Q + 'measuredMixMass': mix, Q + 'measuredReactorMass': reactor, Q + 'measuredBufferMass': buffer,
            Q + 'measuredReceiverMass': receiver}


def payload():
    return {f'line1_{n}': 0. for n in ('water_inlet', 'stock_inlet', 'recirculate', 'to_reactor', 'to_buffer', 'to_receiver',
                                       'to_waste', 'hot_jacket', 'cold_jacket', 'fill_a', 'fill_b')} | {'water_pump': 0., 'stock_pump': 0.}


class HFixDriverTest(unittest.TestCase):
    def run_program(self, program, masses):
        """Feed a time series of (t, mix, reactor); return the stage names in order and the commands at each stage start."""
        d = TripDriver(program)
        cmd = payload()
        starts = {}
        for t, mix, reactor in masses:
            nxt = d.scan(t, row(mix, reactor), cmd)
            if nxt is not None:
                cmd = nxt
            if d.log and d.log[-1]['name'] not in starts:
                starts[d.log[-1]['name']] = dict(cmd)
        return d, starts

    def test_drain_charges_then_drains_without_heel_stop(self):
        series = [(i * .1, 2. + i * .01, 1.) for i in range(0, 700)]  # charge to 8 kg by ~60 s
        series += [(70 + i * .1, max(.45, 9. - i * .02), 1. + min(8.5, i * .02)) for i in range(0, 1500)]  # drains, then stalls
        d, starts = self.run_program('hfix-drain', series)
        names = [s['name'] for s in d.log]
        self.assertEqual(names[:2], ['charge mix', 'mix -> reactor to the mix-low switch'])
        drain = starts['mix -> reactor to the mix-low switch']
        self.assertEqual(drain['line1_to_reactor'], 1.)
        self.assertEqual(drain['line1_water_inlet'], 0.)
        # no heel stop: the drain stage ends on the stall, below the 1.8 kg heel
        self.assertEqual(d.log[1]['reason'], 'stall')
        self.assertLess(d.log[1]['masses_end']['mix'], MIX_HEEL_KG)
        self.assertIsNotNone(d.done_at)

    def test_recirc_program_stages_and_commands(self):
        series = [(i * .1, 2. + i * .01, 1.) for i in range(0, 650)]  # charge reaches 8 kg at 60 s
        t = 65.
        series += [(t + i * .1, 8.1, 1.) for i in range(0, int((HFIX_RECIRC_S + 5) * 10))]  # recirculate by command
        t += HFIX_RECIRC_S + 5
        series += [(t + i * .1, max(MIX_HEEL_KG - .1, 8. - i * .02), 1. + i * .02) for i in range(0, 400)]  # draw to the heel
        t += 40
        series += [(t + i * .1, min(25., 2. + i * .05), 8.) for i in range(0, 1200)]  # feed, then stalls at inlet-high
        d, starts = self.run_program('hfix-recirc', series)
        names = [s['name'] for s in d.log]
        self.assertEqual(names, ['charge mix', 'recirculate by command', 'recirculation stopped, mix -> reactor',
                                 'feed mix to inlet-high, recirculation commanded'])
        self.assertEqual(starts['recirculate by command']['line1_recirculate'], 1.)
        stopped = starts['recirculation stopped, mix -> reactor']
        self.assertEqual((stopped['line1_recirculate'], stopped['line1_to_reactor']), (0., 1.))
        self.assertEqual(d.log[2]['reason'], 'until')  # closed by command at the heel
        recirc_stage = d.log[1]
        self.assertGreaterEqual(recirc_stage['end_s'] - recirc_stage['time_s'], HFIX_RECIRC_S - .2)

    def test_existing_programs_unchanged(self):
        for program in ('high', 'high-a', 'high-b', 'thermal'):
            TripDriver(program)
        self.assertEqual(HFIX_CHARGE_KG, 8.)


if __name__ == '__main__':
    unittest.main()
