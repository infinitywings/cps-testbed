"""S1 W1 (decision D2): register additions, codes, generator constants and template order.

docs/scenarios/S1_W1_PLC_PARITY_20261203_EN.md. The executed PLC parity is setup/check_s1_w1_parity.py (WSL); these
tests pin the static parts: appended words, the three new codes, the opt-in constants (absent keys keep the earlier
programs), the generator validation, and the order of the new statements in the templates.
"""
from __future__ import annotations

import copy
import json
import sys
import types
import unittest
from pathlib import Path

from sim.materialflow import cell_plc, dry_io, dry_plc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'setup'))
import gen_cell_plc  # noqa: E402
import gen_dry_plc  # noqa: E402

DESIGN = ROOT / 'configs/design'
R4_MANIFEST = ROOT / 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1/manifest.json'


def load(name):
    return json.loads((DESIGN / name).read_text())


class RegisterAdditionTests(unittest.TestCase):
    def test_input_word_appended_after_iw521(self):
        self.assertEqual(dry_io.IN['ORecOutcome'], ('w', 1, 521))
        self.assertEqual(dry_io.IN['OColPause'], ('w', 1, 522))
        self.assertEqual((dry_io.W1_N_IW, dry_io.N_IL), (523, 132))  # S1 W4 appends after it

    def test_output_words_appended_after_qw303(self):
        self.assertEqual(dry_io.OUT['ORecReason'], ('w', 1, 303))
        expected = {'OColReq': ('w', 2, 304), 'OColRest': ('w', 2, 306), 'OShipped': ('w', 1, 308),
                    'OColPaused': ('w', 1, 309), 'ODockRefusals': ('w', 1, 310), 'OUDockHold': ('w', 1, 311),
                    'OQ502Outside': ('w', 1, 312)}
        for name, spec in expected.items():
            self.assertEqual(dry_io.OUT[name], spec, name)
        self.assertEqual((dry_io.W1_N_QW, dry_io.N_QL), (313, 162))  # S1 W4 appends after it

    def test_written_layouts(self):
        self.assertEqual((dry_io.S06P_N_IW, dry_io.S06P_N_QW), (522, 304))
        self.assertEqual(dry_io.WRITTEN_WORD_LAYOUTS[:3], (519, 522, 523))  # S1 W4 adds the current 574

    def test_legacy_and_s06p_written_images_convert(self):
        for n_iw in (519, 522):
            words = list(range(1, n_iw + 1))
            longs = list(range(10001, 10001 + 4 * dry_io.N_IL))
            out = dry_io.from_legacy_written(words + longs)
            self.assertEqual(len(out), dry_io.N_IW + 4 * dry_io.N_IL)
            self.assertEqual(out[:n_iw], words)
            self.assertEqual(out[n_iw:dry_io.N_IW], [0] * (dry_io.N_IW - n_iw))
            self.assertEqual(out[dry_io.N_IW:], longs)
        current = list(range(dry_io.N_IW + 4 * dry_io.N_IL))
        self.assertEqual(dry_io.from_legacy_written(current), current)
        with self.assertRaises(ValueError):
            dry_io.from_legacy_written([0] * (520 + 4 * dry_io.N_IL))

    def test_legacy_projection_counts_nonzero_appended_words(self):
        qw = [7] * dry_io.LEGACY_N_QW + [0] * (dry_io.N_QW - dry_io.LEGACY_N_QW)
        self.assertEqual(dry_io.legacy_qw(qw), ([7] * 300, 0))
        qw[dry_io.OUT['ODockRefusals'][2]] = 2
        self.assertEqual(dry_io.legacy_qw(qw)[1], 1)

    def test_st_io_declares_the_new_words(self):
        decl = dry_io.st_declarations()
        for name in ('OColPause', 'OColReq', 'OColRest', 'OShipped', 'OColPaused', 'ODockRefusals', 'OUDockHold',
                     'OQ502Outside'):
            self.assertIn(name, decl)


class CodeTests(unittest.TestCase):
    def test_existing_codes_unchanged_and_new_codes_appended(self):
        self.assertEqual(cell_plc.REASONS.index('execution_uncertain') + 1, 12)
        self.assertEqual(cell_plc.REASONS.index('dock_full') + 1, 13)
        self.assertEqual(len(cell_plc.REASONS), 13)
        self.assertEqual(cell_plc.FAULTS[7], 'plc_safe_latch')
        self.assertEqual(cell_plc.FAULTS[8], 'dock_full_hold_timeout')
        self.assertEqual(cell_plc.PROOF_REASONS.index('measured_contact_proof') + 1, 8)
        self.assertEqual(cell_plc.PROOF_REASONS.index('retained_lid_outside_seated_domain') + 1, 9)
        self.assertEqual(len(cell_plc.PROOF_REASONS), 9)


@unittest.skipUnless(R4_MANIFEST.exists(), 'R4-P1 manifest (outputs/) not present')
class CellConstantTests(unittest.TestCase):
    """R4-P1's run-time transfer plan; its unload plan is v2 (no hold) and its proof plan v8."""

    def setUp(self):
        m = json.loads(R4_MANIFEST.read_text())
        self.transfer, self.unload_v2, self.v8 = m['robot_transfer_plan'], m['unload_plan'], m['q502_proof_plan']
        self.unload_v3 = copy.deepcopy(self.unload_v2)
        v3 = load('robot_unloading_v3.json')
        self.unload_v3.update(dock_full_retry_s=v3['dock_full_retry_s'], dock_full_max_hold_s=v3['dock_full_max_hold_s'])
        self.v9 = copy.deepcopy(self.v8)
        self.v9['maximum_recoverable_lid_offset_y_m'] = load('q502_retention_v9.json')['maximum_recoverable_lid_offset_y_m']

    def test_v8_and_unload_without_hold_keep_the_features_off(self):
        c = gen_cell_plc.constants(self.transfer, self.unload_v2, self.v8, 18)
        self.assertEqual((c['u_dock_full_retry'], c['u_dock_full_retry_ticks'], c['u_dock_full_max_hold_ticks']),
                         ('FALSE', 0, 0))
        self.assertEqual(c['lid_recoverable'], 'FALSE')

    def test_unload_v3_and_q502_v9_turn_them_on(self):
        c = gen_cell_plc.constants(self.transfer, self.unload_v3, self.v9, 18)
        self.assertEqual((c['u_dock_full_retry'], c['u_dock_full_retry_ticks'], c['u_dock_full_max_hold_ticks']),
                         ('TRUE', 1200, 720000))
        self.assertEqual(c['lid_recoverable'], 'TRUE')
        self.assertEqual(float(c['maximum_recoverable_lid_offset_y_m']), 0.0016)
        self.assertLess(float(c['maximum_lid_body_tag_offset_y_m']), float(c['maximum_recoverable_lid_offset_y_m']))

    def test_v8_and_v9_differ_only_in_the_recoverable_domain(self):
        a = gen_cell_plc.constants(self.transfer, self.unload_v3, self.v8, 18)
        b = gen_cell_plc.constants(self.transfer, self.unload_v3, self.v9, 18)
        self.assertEqual({k for k in a if a[k] != b[k]}, {'lid_recoverable', 'maximum_recoverable_lid_offset_y_m'})

    def test_validation(self):
        half = copy.deepcopy(self.unload_v3)
        del half['dock_full_max_hold_s']
        with self.assertRaises(ValueError):
            gen_cell_plc.constants(self.transfer, half, self.v9, 18)
        narrow = copy.deepcopy(self.v9)
        narrow['maximum_recoverable_lid_offset_y_m'] = narrow['maximum_lid_body_tag_offset_y_m']
        with self.assertRaises(ValueError):
            gen_cell_plc.constants(self.transfer, self.unload_v3, narrow, 18)
        body = copy.deepcopy(self.v9)
        body['alignment_reference'] = 'body'
        with self.assertRaises(ValueError):
            gen_cell_plc.constants(self.transfer, self.unload_v3, body, 18)

    def test_rendered_program_resolves(self):
        text = gen_cell_plc.render(gen_cell_plc.constants(self.transfer, self.unload_v3, self.v9, 18))
        self.assertIn('ReplyReason = 13', text)
        self.assertIn('Finish(V := 3, R := 9', text)


@unittest.skipUnless(R4_MANIFEST.exists(), 'R4-P1 manifest (outputs/) not present')
class DryConstantTests(unittest.TestCase):
    def setUp(self):
        self.m = json.loads(R4_MANIFEST.read_text())

    def test_r4_manifest_keeps_collection_off(self):
        c, _ = gen_dry_plc.constants(self.m)
        self.assertEqual((c['out_collection'], c['out_rest_ticks']), ('FALSE', 0))
        self.assertEqual((c['out_route_zones'], c['out_storage_offset']), (8, 4))

    def test_boundary_collection_turns_it_on(self):
        m = copy.deepcopy(self.m)
        m['outbound_plan']['boundary_collection'] = load('outbound_receiving_v4.json')['boundary_collection']
        c, _ = gen_dry_plc.constants(m)
        self.assertEqual((c['out_collection'], c['out_rest_ticks']), ('TRUE', 36000))
        m['outbound_plan']['boundary_collection'] = {'rest_s': 0}
        with self.assertRaises(ValueError):
            gen_dry_plc.constants(m)


class TemplateOrderTests(unittest.TestCase):
    def setUp(self):
        self.out = (ROOT / 'plc/dry_line/Outbound.st.in').read_text(encoding='utf-8')
        self.cell = (ROOT / 'plc/robot_cell/RobotCellControl.st.in').read_text(encoding='utf-8')
        self.prog = (ROOT / 'plc/dry_line/DryLineProgram.st.in').read_text(encoding='utf-8')

    def test_dock_full_refusal_after_code_5_before_code_6(self):
        i5, i13, i6 = (self.out.index(f'Message := {k};') for k in (5, 13, 6))
        self.assertLess(i5, i13)
        self.assertLess(i13, i6)
        self.assertIn('IF $out_collection$ THEN', self.out[i5:i13])

    def test_collect_runs_after_the_transport_step(self):
        self.assertLess(self.out.index('T.Step(Tick := Tick'), self.out.index('Collect(Tick := Tick'))

    def test_pause_is_read_before_the_outbound_step(self):
        self.assertLess(self.prog.index('O.SetPause('), self.prog.index('O.Step('))

    def test_unload_hold_and_proof_flag_are_guarded_by_their_opt_in(self):
        self.assertIn('IF $u_dock_full_retry$ AND ReplyReason = 13 AND AwaitOp = 1 AND State = S#U_BIND', self.cell)
        self.assertIn('ELSIF $lid_recoverable$ AND LidPresent', self.cell)


class EncodeTests(unittest.TestCase):
    """The twin's appended outputs from receiving/unloading/q502 state (stub twin)."""

    def twin(self):
        o = types.SimpleNamespace(collection={'rest_s': 60}, collection_enabled=False, rest_start={'GOOD': ('A000', 600)},
                                  shipped=[{'item_id': 'B000'}], events=[{'operation': 'dock_full_refusal'}, {'operation': 'x'}],
                                  collection_requests=lambda: [{'item_id': 'A000', 'route': 'GOOD'}])
        unl = types.SimpleNamespace(dock_full_since=1200)
        cell = types.SimpleNamespace(cell=types.SimpleNamespace(unloading=unl), proof=types.SimpleNamespace(outside_seated=True))
        return types.SimpleNamespace(outbound=o, cell=cell, dock_scan=(0, 0))

    def test_appended_outputs(self):
        tw = self.twin()
        e = dry_plc.encode_s1_w1(tw)
        a = cell_plc.item_code('A000')
        self.assertEqual(e, {'OColReq': [a, 0], 'OColRest': [a, 0], 'OShipped': [1], 'OColPaused': [1],
                             'ODockRefusals': [1], 'OUDockHold': [1], 'OQ502Outside': [1]})
        self.assertEqual(tw.dock_scan, (2, 1))
        tw.outbound.events.append({'operation': 'dock_full_refusal'})
        self.assertEqual(dry_plc.encode_s1_w1(tw)['ODockRefusals'], [2])

    def test_appended_outputs_are_zero_when_the_features_are_off(self):
        tw = self.twin()
        tw.outbound.collection, tw.outbound.rest_start, tw.outbound.shipped, tw.outbound.events = None, {}, [], []
        tw.outbound.collection_requests = lambda: []
        tw.cell.cell.unloading.dock_full_since = None
        tw.cell.proof.outside_seated = False
        self.assertEqual(set(map(tuple, dry_plc.encode_s1_w1(tw).values())), {(0,), (0, 0)})
        tw.cell.cell.unloading = None
        self.assertEqual(dry_plc.encode_s1_w1(tw)['OUDockHold'], [0])


if __name__ == '__main__':
    unittest.main()
