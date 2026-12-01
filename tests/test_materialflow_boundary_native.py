"""S0-1N: dock_full hold-and-retry in the unloading controller, and the boundary exit of physical custody (no plant)."""
import json
import unittest
from dataclasses import replace
from pathlib import Path

from sim.materialflow.handling import HandlingImage
from sim.materialflow.receiving import EntryReading
from sim.materialflow.transfers import PhysicalCustody
from sim.materialflow.unloading import UnloadControl, UnloadImage

ROOT = Path(__file__).resolve().parents[1]
V3 = json.loads((ROOT / 'configs/design/robot_unloading_v3.json').read_text())
V2 = json.loads((ROOT / 'configs/design/robot_unloading_v2.json').read_text())


def bound(plan):
    u = UnloadControl(plan)
    u.start('A000', 'A', 'REJECT', 1.126, 0, proof_verdict='REJECT', fixture_clear=True)
    i = UnloadImage(HandlingImage(q_tag='A000', q_load_kg=1.126, q_stopped=True), EntryReading(robot_clear=True), True)
    for tick in (0, 30):
        u.step(tick, replace(i, handling=replace(i.handling, motion_done=True, motion_token=u.token())))
    u.step(750, replace(i, handling=replace(i.handling, jaws_closed=True)))
    assert u.state == 'U_BIND'
    return u, i


class DockFullHoldTest(unittest.TestCase):
    def test_v3_profile_is_v2_plus_the_sink(self):
        self.assertEqual(V3['outbound_profile'], 'configs/design/outbound_receiving_v4.json')
        for k, v in V2.items():
            if k not in ('id', 'status', 'outbound_profile', 'previous_profile'):
                self.assertEqual(V3[k], v, k)

    def test_dock_full_refusal_holds_and_retries(self):
        u, i = bound(V3)
        self.assertEqual(u.drain_messages()[0]['sequence'], 1)
        u.step(780, i, ({'epoch': 1, 'sequence': 1, 'accepted': False, 'reason': 'dock_full'},))
        self.assertEqual(u.state, 'U_BIND')
        self.assertEqual(u.reported_owner['A000'], 'Q502')
        self.assertEqual(u.drain_messages(), [])  # no retry before the declared interval
        u.step(1980, i)  # 2 s after the refusal
        retry = u.drain_messages()
        self.assertEqual([(m['operation'], m['sequence']) for m in retry], [('reserve_original_body', 2)])
        u.step(2010, i, ({'epoch': 1, 'sequence': 2, 'accepted': True},))
        self.assertEqual(u.state, 'U_COMMIT')
        self.assertEqual([e['event'] for e in u.events if 'event' in e], ['dock_full_hold', 'dock_full_released'])

    def test_long_refusal_never_times_out_the_binding_until_the_hold_limit(self):
        u, i = bound(V3)
        u.drain_messages()
        tick, seq = 780, 1
        for _ in range(100):  # 100 refusals, about 200 s: each retry restarts the binding timeout
            u.step(tick, i, ({'epoch': 1, 'sequence': seq, 'accepted': False, 'reason': 'dock_full'},))
            self.assertEqual(u.state, 'U_BIND')
            tick += 1200
            u.step(tick, i)
            seq = u.drain_messages()[0]['sequence']
            tick += 30
        self.assertIsNone(u.fault_reason)

    def test_hold_limit_faults(self):
        u, i = bound({**V3, 'dock_full_max_hold_s': 5.})
        u.drain_messages()
        u.step(780, i, ({'epoch': 1, 'sequence': 1, 'accepted': False, 'reason': 'dock_full'},))
        u.step(1980, i)
        u.drain_messages()
        u.step(4800, i, ({'epoch': 1, 'sequence': 2, 'accepted': False, 'reason': 'dock_full'},))
        self.assertEqual((u.state, u.fault_reason), ('FAULT_HELD', 'dock_full_hold_timeout'))

    def test_other_refusals_and_v2_still_fault(self):
        u, i = bound(V3)
        u.drain_messages()
        u.step(780, i, ({'epoch': 1, 'sequence': 1, 'accepted': False, 'reason': 'entry_unavailable'},))
        self.assertEqual(u.fault_reason, 'receiver_binding_denied:entry_unavailable')
        u, i = bound(V2)
        u.drain_messages()
        u.step(780, i, ({'epoch': 1, 'sequence': 1, 'accepted': False, 'reason': 'dock_full'},))
        self.assertEqual(u.fault_reason, 'receiver_binding_denied:dock_full')


class BoundaryExitTest(unittest.TestCase):
    def custody(self):
        c = PhysicalCustody({'SRC'}, {'native.outbound_contact'})
        c.admit('A000', '/World/Bodies/A000', 'SRC', now=0)
        c.items['A000']['owner'] = 'REJECT_07'
        return c

    def witness(self, zone='REJECT_07', tick=10, **checks):
        base = {'last_zone': True, 'collection_requested': True, 'fully_inside': True, **checks}
        return {'observer': 'native.outbound_contact', 'tick': tick, 'body_path': '/World/Bodies/A000', 'zone': zone,
                'kind': 'boundary_exit', 'checks': base}

    def test_exit_from_last_zone(self):
        c = self.custody()
        self.assertTrue(c.observe_boundary_exit('A000', 'REJECT_07', self.witness(), now=10, terminal_zones={'GOOD_07', 'REJECT_07'}))
        self.assertEqual(c.items['A000']['owner'], 'BOUNDARY_SINK')
        self.assertEqual(c.events[-1]['event'], 'boundary_exit')

    def test_no_exit_before_the_last_zone(self):
        c = self.custody()
        c.items['A000']['owner'] = 'REJECT_06'
        with self.assertRaises(ValueError):
            c.observe_boundary_exit('A000', 'REJECT_06', self.witness('REJECT_06'), now=10, terminal_zones={'GOOD_07', 'REJECT_07'})

    def test_witness_must_show_the_body_inside(self):
        c = self.custody()
        self.assertFalse(c.observe_boundary_exit('A000', 'REJECT_07', self.witness(fully_inside=False), now=10,
                                                 terminal_zones={'GOOD_07', 'REJECT_07'}))
        self.assertEqual(c.items['A000']['owner'], 'REJECT_07')


if __name__ == '__main__':
    unittest.main()
