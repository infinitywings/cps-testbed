"""M1e-a reader revision 13 (docs/scenarios/S1_M1EA_SMOKE_20261204_EN.md): offline rebuilds of findings 11 and 12."""
import unittest
from pathlib import Path

from setup import audit_dry_plc_trace as dry_reader
from setup import gate_c_evidence as evidence

ROOT = Path(__file__).resolve().parents[1]


def plc_sequences(n):
    """The sequence numbers DryPLCLoop writes, one per transaction (sim/materialflow/dry_plc.py)."""
    sequence, out = 0, []
    for _ in range(n):
        sequence = sequence % 65535 + 1
        out.append(sequence)
    return out


def bounded(pairs):
    """setup/audit_gate_c.py's G3 bound judgement, verbatim."""
    return {k: all(x.get('latency_s') is not None and x['latency_s'] <= x['bound_s'] + 1e-9 for x in v if not x.get('receipt_only'))
            for k, v in pairs.items()}


class Finding11SequenceWrap(unittest.TestCase):
    def test_driver_wraps_at_65535(self):
        source = (ROOT / 'sim/materialflow/dry_plc.py').read_text(encoding='utf-8')
        self.assertIn('self.sequence = self.sequence % 65535 + 1', source)
        self.assertEqual(dry_reader.SEQUENCE_WRAP, 65535)

    def test_smoke_v7_trace_length_fails_old_rule_and_passes_13a(self):
        rows = plc_sequences(87092)  # smoke_v7: K 34,837 + C 34,837 + S 17,418
        self.assertEqual(rows[65535], 1)  # row 65,536 (frame 157,290) carries seq 1 again
        self.assertFalse(all(seq == i + 1 for i, seq in enumerate(rows)))
        self.assertTrue(all(seq == dry_reader.expected_sequence(i) for i, seq in enumerate(rows)))

    def test_identical_below_the_wrap(self):
        rows = plc_sequences(65535)
        self.assertTrue(all(dry_reader.expected_sequence(i) == i + 1 == seq for i, seq in enumerate(rows)))

    def test_a_gap_still_fails(self):
        rows = plc_sequences(70000)
        del rows[66000]
        self.assertFalse(all(seq == dry_reader.expected_sequence(i) for i, seq in enumerate(rows)))


class Finding12EndOfRecord(unittest.TestCase):
    def pairs(self):
        belt = lambda zone, t, lat: {'zone': zone, 'command_s': t, 'from': 0.0, 'to': 0.04, 'response_s': None if lat is None else t + lat,
                                     'latency_s': lat, 'bound_s': 0.2, 'reached_s': None, 'superseded': False}
        return {'belt_speed': [belt('STAGE03_A', 1000.0, 0.1), belt('STAGE02_A', 1741.8, None), belt('STAGE01_A', 1741.8, None)],
                'filler_mechanism': [], 'dosing_head': [],
                'wet_valve': [{'command': 'line1_fill_a', 'staged_native_s': 500.0, 'latency_s': 0.1, 'bound_s': 1.0, 'receipt_latency_s': 0.0,
                               'receipt_only': False}],
                'robot_goal': []}

    def ends(self):
        return {'belt_speed': 1741.8, 'filler_mechanism': 1741.8, 'dosing_head': 1741.8, 'wet_valve': 600.0, 'robot_goal': 1741.8}

    def test_smoke_v7_belt_pairs_fail_old_rule_and_become_receipt_only(self):
        pairs = self.pairs()
        self.assertFalse(bounded(pairs)['belt_speed'])  # finding 12
        self.assertEqual(evidence.mark_end_of_record(pairs, self.ends()), 2)
        self.assertTrue(all(bounded(pairs).values()))
        marked = [x['zone'] for x in pairs['belt_speed'] if x.get('end_of_record')]
        self.assertEqual(marked, ['STAGE02_A', 'STAGE01_A'])

    def test_missing_response_mid_record_is_still_judged(self):
        pairs = self.pairs()
        pairs['belt_speed'][0]['latency_s'] = None
        evidence.mark_end_of_record(pairs, self.ends())
        self.assertFalse(pairs['belt_speed'][0].get('receipt_only'))
        self.assertFalse(bounded(pairs)['belt_speed'])

    def test_late_response_is_still_judged(self):
        pairs = self.pairs()
        pairs['belt_speed'][0]['latency_s'] = 0.3
        evidence.mark_end_of_record(pairs, self.ends())
        self.assertFalse(bounded(pairs)['belt_speed'])

    def test_responded_pair_near_the_end_keeps_being_judged(self):
        pairs = self.pairs()
        pairs['belt_speed'][1]['latency_s'] = 0.0
        evidence.mark_end_of_record(pairs, self.ends())
        self.assertNotIn('end_of_record', pairs['belt_speed'][1])

    def test_wet_valves_use_native_time(self):
        pairs = self.pairs()
        pairs['wet_valve'].append({'command': 'line1_to_buffer', 'staged_native_s': 599.5, 'latency_s': None, 'bound_s': 1.0,
                                   'receipt_latency_s': 0.0, 'receipt_only': False})
        pairs['wet_valve'].append({'command': 'line1_to_receiver', 'staged_native_s': 598.0, 'latency_s': None, 'bound_s': 1.0,
                                   'receipt_latency_s': 0.0, 'receipt_only': False})
        evidence.mark_end_of_record(pairs, self.ends())
        self.assertTrue(pairs['wet_valve'][1].get('end_of_record'))
        self.assertFalse(pairs['wet_valve'][2].get('receipt_only'))
        self.assertFalse(bounded(pairs)['wet_valve'])

    def test_no_change_without_unresponded_pairs_at_the_end(self):
        pairs = self.pairs()
        pairs['belt_speed'] = pairs['belt_speed'][:1]
        self.assertEqual(evidence.mark_end_of_record(pairs, self.ends()), 0)


if __name__ == '__main__':
    unittest.main()
