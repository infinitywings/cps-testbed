"""S0-6P acceptance item 2: the dry-line register spec after the reconciliation words were appended.

docs/scenarios/S0_6_PLC_RECONCILIATION_20261203_EN.md. Every pre-S0-6P field keeps its word or LINT offset, the new
fields pack and unpack, legacy-layout traces convert, and the twin maps the reconciled states and decision words.
"""
from __future__ import annotations

import types
import unittest

from sim.materialflow import cell_plc, dry_io, dry_plc

NEW_INPUTS = ('ORecSeq', 'ORecItem', 'ORecOutcome')
NEW_OUTPUTS = ('ORecReq', 'ORecAck', 'ORecReason')
# S1 W1 appended further words after these (tests/test_s1_w1_parity.py); they are excluded from the legacy layout too.
LATER_INPUTS = ('OColPause', 'IdExit', 'OHi', 'IdBind', 'SHi', 'PStopSeq', 'PStopCmd')  # S1 W1, S1 W4, S1 W5
LATER_OUTPUTS = ('OColReq', 'OColRest', 'OShipped', 'OColPaused', 'ODockRefusals', 'OUDockHold', 'OQ502Outside',
                 'IdFault', 'IdFaultCode', 'IdBinds', 'IdFrees', 'IdBindSlot', 'IdOverflow', 'IdSlotHi',
                 'PStopState', 'PStopAck', 'PStopRefused', 'PStopInFlight', 'PStopHeldOrders', 'PStopWet')  # S1 W1, W4, W5
# The pre-S0-6P totals (R4-P1 build, 16 November 2026).
LEGACY_TOTALS = {'N_IW': 519, 'N_IL': 132, 'N_QW': 300, 'N_QL': 162}


class LegacyOffsetTests(unittest.TestCase):
    def legacy(self, fields, new):
        return dry_io.layout([f for f in fields if f[0] not in new + LATER_INPUTS + LATER_OUTPUTS])

    def test_legacy_totals(self):
        _, n_iw, n_il = self.legacy(dry_io.INPUTS, NEW_INPUTS)
        _, n_qw, n_ql = self.legacy(dry_io.OUTPUTS, NEW_OUTPUTS)
        self.assertEqual({'N_IW': n_iw, 'N_IL': n_il, 'N_QW': n_qw, 'N_QL': n_ql}, LEGACY_TOTALS)
        self.assertEqual((dry_io.LEGACY_N_IW, dry_io.LEGACY_N_QW), (519, 300))

    def test_every_existing_field_keeps_its_offset(self):
        for fields, table, new in ((dry_io.INPUTS, dry_io.IN, NEW_INPUTS), (dry_io.OUTPUTS, dry_io.OUT, NEW_OUTPUTS)):
            old, _, _ = self.legacy(fields, new)
            for name, spec in old.items():
                self.assertEqual(table[name], spec, name)

    def test_new_fields_are_appended_words(self):
        self.assertEqual(dry_io.IN['ORecSeq'], ('w', 1, 519))
        self.assertEqual(dry_io.IN['ORecItem'], ('w', 1, 520))
        self.assertEqual(dry_io.IN['ORecOutcome'], ('w', 1, 521))
        self.assertEqual(dry_io.OUT['ORecReq'], ('w', 2, 300))
        self.assertEqual(dry_io.OUT['ORecAck'], ('w', 1, 302))
        self.assertEqual(dry_io.OUT['ORecReason'], ('w', 1, 303))
        self.assertEqual((dry_io.S06P_N_IW, dry_io.N_IL, dry_io.S06P_N_QW, dry_io.N_QL), (522, 132, 304, 162))

    def test_located_declarations_of_existing_fields_unchanged(self):
        decl = dry_io.st_declarations()
        self.assertIn('PickClear_1 AT %IW518 : UINT;', decl)
        self.assertIn('Overflow_1 AT %QW299 : UINT;', decl)
        self.assertIn('Tick_1 AT %IL0 : LINT;', decl)
        self.assertIn('ORecSeq_1 AT %IW519 : UINT;', decl)
        self.assertIn('ORecReason_1 AT %QW303 : UINT;', decl)


class PackRoundTripTests(unittest.TestCase):
    def test_new_inputs_pack(self):
        words, lints = dry_io.pack_inputs({'ORecSeq': [3], 'ORecItem': [2007], 'ORecOutcome': [2], 'PickClear': [1],
                                           'Tick': [123456]})
        self.assertEqual(words[519:522], [3, 2007, 2])
        self.assertEqual(words[518], 1)
        self.assertEqual(lints[0], 123456)

    def test_new_outputs_unpack(self):
        qw = list(range(dry_io.N_QW))
        out = dry_io.unpack_outputs(qw, [0] * dry_io.N_QL)
        self.assertEqual(out['ORecReq'], [300, 301])
        self.assertEqual(out['ORecAck'], [302])
        self.assertEqual(out['ORecReason'], [303])
        self.assertEqual(out['Overflow'], [299])

    def test_legacy_written_conversion(self):
        legacy = list(range(1, dry_io.LEGACY_N_IW + 1)) + [7] * (4 * dry_io.N_IL)
        regs = dry_io.from_legacy_written(legacy)
        self.assertEqual(len(regs), dry_io.N_IW + 4 * dry_io.N_IL)
        self.assertEqual(regs[:dry_io.LEGACY_N_IW], legacy[:dry_io.LEGACY_N_IW])
        self.assertEqual(regs[dry_io.LEGACY_N_IW:dry_io.N_IW], [0] * (dry_io.N_IW - dry_io.LEGACY_N_IW))
        self.assertEqual(regs[dry_io.N_IW:], legacy[dry_io.LEGACY_N_IW:])
        self.assertEqual(dry_io.from_legacy_written(regs), regs)
        with self.assertRaises(ValueError):
            dry_io.from_legacy_written(legacy[:-1])

    def test_legacy_qw_projection(self):
        qw = [5] * dry_io.LEGACY_N_QW + [0, 2007, 1, 0]
        head, nonzero = dry_io.legacy_qw(qw)
        self.assertEqual(head, [5] * dry_io.LEGACY_N_QW)
        self.assertEqual(nonzero, 2)


class TwinMappingTests(unittest.TestCase):
    def test_reconciled_states_encode(self):
        self.assertEqual(dry_plc.RES_STATES['RECONCILED_RECEIVED'], 6)
        self.assertEqual(dry_plc.RES_STATES['RECONCILED_DIVERTED'], 7)
        self.assertEqual(dry_plc.RES_STATES['FAULT_HELD'], 4)
        self.assertEqual(dry_plc.REC_OUTCOMES, {'RECONCILED_RECEIVED': 1, 'RECONCILED_DIVERTED': 2})

    def stub(self, state=None, error=None):
        def reconcile_held(item_id, witness, tick):
            if error:
                raise ValueError(error)
            return {'state': state}
        return types.SimpleNamespace(rec_seq=0, outbound=types.SimpleNamespace(reconcile_held=reconcile_held))

    def test_decision_words_and_sequence(self):
        twin = self.stub('RECONCILED_RECEIVED')
        item = 'B000'
        words = dry_plc.DryTwin.reconcile(twin, 10, item, {})
        self.assertEqual(words, {'ORecSeq': [1], 'ORecItem': [cell_plc.item_code(item)], 'ORecOutcome': [1]})
        twin.outbound.reconcile_held = lambda i, w, t: {'state': 'RECONCILED_DIVERTED'}
        self.assertEqual(dry_plc.DryTwin.reconcile(twin, 11, item, {})['ORecSeq'], [2])
        self.assertEqual(dry_plc.DryTwin.reconcile(twin, 12, item, {})['ORecOutcome'], [2])

    def test_refused_witness_writes_nothing(self):
        twin = self.stub(error='stale witness')
        with self.assertRaises(ValueError):
            dry_plc.DryTwin.reconcile(twin, 10, 'B000', {})
        self.assertEqual(twin.rec_seq, 0)


if __name__ == '__main__':
    unittest.main()
