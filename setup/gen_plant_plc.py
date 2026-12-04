"""Generate plc/plant/PlantControl.st (phase C1): the R4 dry-line program plus plan P's wet program on one runtime.

- The dry part is assembled exactly as setup/gen_dry_plc.py assembles DryLineControl.st (same functions, same inputs).
- The wet part is plc/wet_line/WetLineControl.st (plan P, frozen) lifted verbatim: its function blocks unchanged, its
  program variables prefixed W_, its located I/O shifted to %IW600 / %IL200 / %QW400 / %QL200 (served by the second
  Modbus plugin on port 15206), its statements appended as a second, independent request channel.
- Declared external-dosing patches to the lifted wet statements (the coupled cycle doses from the dry fillers):
  1. the per-batch downstream hold is off (W_Hold1 := FALSE; W_Hold2 := FALSE), as RecipePLC with downstream_hold False;
  2. the dosing-head section (sequencers A1/B1/A2/B2) is wrapped in IF FALSE THEN ... END_IF.
- W3b release hold (docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md), in every plant program: LineRecipe.Scan gains
  ReleaseHold / ReleaseHoldMode; cool -> release waits while ReleaseHold; with the mode and Released > 0 the charge plan
  uses the declared planning heel; outputs RHeldNow, RHeldEpisodes, RHeelKg. The body sets W_RHold1/2 := FALSE, passes
  the mode literal and writes the appended words QW511..517 / QL219..220 inside IF <mode>. wet_parts(release_hold=False)
  (every program generated from a manifest without the plan key) compiles this code with the constant FALSE; gate C
  (setup/gen_plant_gc_plc.py) opts in from the plan key and replaces W_RHold1/2 with the hold condition.
- S1 W5 planned stop (docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md), in every plant program: LineRecipe.Scan gains
  PStopHold; while it is set no batch is charged, no CIP starts and a cooled batch waits at its release point (PHeldNow).
  The body sets W_PHold := <mode> AND (dry state STOPPING or STOPPED), passes it to both Scan calls and, after the scans,
  writes the held codes W_PHeld1/2 (1 wait, 8 release point, 10 done; no discharge open; gate C adds its head term), the
  dry part's PStopWetHeld / PStopWetFree, and the appended words QW518..521, all inside IF <mode>. The dry part's
  PStopWetHeld starts FALSE in a plant program. The mode is TRUE only when the manifest's plan declares planned_stop.
The generator refuses to write if any patch anchor is missing or any placeholder is left.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
import gen_cell_plc  # noqa: E402
import gen_dry_plc as dry  # noqa: E402
from sim.materialflow import planned_stop as ps  # noqa: E402

WET = ROOT / 'plc/wet_line/WetLineControl.st'
OUTPUT = ROOT / 'plc/plant/PlantControl.st'
CONSTANTS = ROOT / 'plc/plant/plan_constants.json'
OFFSETS = {'IW': 600, 'IL': 200, 'QW': 400, 'QL': 200}


def dry_text(m):
    """setup/gen_dry_plc.py main(), without writing its files (S1 W4: the same assembly function)."""
    return dry.assemble(m)


RELEASE_HOLD_OFF = ('    W_RHold1 := FALSE;  (* W3b release hold: off unless the plan declares it (gate C) *)\n'
                    '    W_RHold2 := FALSE;\n')
RELEASE_HOLD_WORDS = (('RQOn', 'QW', 111), ('RQHold1', 'QW', 112), ('RQHold2', 'QW', 113), ('RQHeld1', 'QW', 114),
                      ('RQHeld2', 'QW', 115), ('RQEp1', 'QW', 116), ('RQEp2', 'QW', 117), ('RQHeel1', 'QL', 19), ('RQHeel2', 'QL', 20))


def release_hold_fb(fbs):
    """W3b: the LineRecipe patches (declared; applied to every plant program, active only through ReleaseHoldMode)."""
    def one(old, new):
        nonlocal fbs
        if fbs.count(old) != 1:
            raise ValueError('W3b release-hold anchor missing or repeated: ' + old.strip()[:90])
        fbs = fbs.replace(old, new)
    one('    Since, HoldS, HeelShare, DownstreamShare, StockTarget : LREAL := 0.0;\n',
        '    Since, HoldS, HeelShare, DownstreamShare, StockTarget : LREAL := 0.0;\n'
        '    RHeldNow : BOOL := FALSE;  (* W3b: at the release point and held this scan *)\n'
        '    RHeldEpisodes : INT := 0;  (* W3b: releases held for at least one scan *)\n'
        '    RHeelKg : LREAL := 0.0;  (* W3b: buffer + receiver at the last cool -> release *)\n')
    one('    Hold : BOOL;\n', '    Hold : BOOL;\n    RHold, RMode, RHeldSeen : BOOL;\n')
    one('          HeelD := Buffer + Receiver;\n',
        '          HeelD := Buffer + Receiver;\n'
        '          IF RMode AND Released > 0 THEN HeelD := 1.75; END_IF;  (* W3b: declared planning heel (heel-compensated blend) *)\n')
    one('        IF Phase = 7 AND TR <= ReleaseK THEN Enter(ToPhase := 8); END_IF;\n',
        '        IF Phase = 7 AND TR <= ReleaseK THEN\n'
        '          IF RHold THEN  (* W3b: the cooled batch waits in the reactor until the receiver has drained *)\n'
        '            RHeldNow := TRUE; RHeldSeen := TRUE;\n'
        '          ELSE\n'
        '            IF RHeldSeen THEN RHeldEpisodes := RHeldEpisodes + 1; END_IF;\n'
        '            RHeldSeen := FALSE; RHeelKg := Buffer + Receiver;\n'
        '            Enter(ToPhase := 8);\n'
        '          END_IF;\n'
        '        END_IF;\n')
    one('      DownstreamHold : BOOL;\n    END_VAR\n', '      DownstreamHold : BOOL;\n      ReleaseHold, ReleaseHoldMode : BOOL;\n    END_VAR\n')
    one('    Receiver := ReceiverKg; TR := ReactorK; Hold := DownstreamHold;\n',
        '    Receiver := ReceiverKg; TR := ReactorK; Hold := DownstreamHold;\n'
        '    RHold := ReleaseHold; RMode := ReleaseHoldMode; RHeldNow := FALSE;\n')
    return fbs


def release_hold_body(body, var_block, mode):
    """W3b: the program-body patches; mode is the literal written into the Scan calls and the register block."""
    lit = 'TRUE' if mode else 'FALSE'

    def one(old, new):
        nonlocal body
        if body.count(old) != 1:
            raise ValueError('W3b release-hold anchor missing or repeated: ' + old.strip()[:90])
        body = body.replace(old, new)
    one('    W_Hold2 := FALSE;\n', '    W_Hold2 := FALSE;\n' + RELEASE_HOLD_OFF)
    one('ReceiverKg := W_X[6], ReactorK := W_X[17], DownstreamHold := W_Hold1);',
        f'ReceiverKg := W_X[6], ReactorK := W_X[17], DownstreamHold := W_Hold1,\n            ReleaseHold := W_RHold1, ReleaseHoldMode := {lit});')
    one('ReceiverKg := W_X[14], ReactorK := W_X[18], DownstreamHold := W_Hold2);',
        f'ReceiverKg := W_X[14], ReactorK := W_X[18], DownstreamHold := W_Hold2,\n              ReleaseHold := W_RHold2, ReleaseHoldMode := {lit});')
    one('  W_AllDone := BOOL_TO_UINT(W_DoneNow);\n',
        f'  IF {lit} THEN  (* W3b release hold: appended words, written only when the plan declares the hold *)\n'
        '    W_RQOn := 1;\n'
        '    W_RQHold1 := BOOL_TO_UINT(W_RHold1); W_RQHold2 := BOOL_TO_UINT(W_RHold2);\n'
        '    W_RQHeld1 := BOOL_TO_UINT(W_L1.RHeldNow); W_RQHeld2 := BOOL_TO_UINT(W_L2.RHeldNow);\n'
        '    W_RQEp1 := INT_TO_UINT(W_L1.RHeldEpisodes); W_RQEp2 := INT_TO_UINT(W_L2.RHeldEpisodes);\n'
        '    W_RQHeel1 := LREAL_TO_LINT(W_L1.RHeelKg * 1099511627776.0); W_RQHeel2 := LREAL_TO_LINT(W_L2.RHeelKg * 1099511627776.0);\n'
        '  END_IF;\n'
        '  W_AllDone := BOOL_TO_UINT(W_DoneNow);\n')
    decls = ''.join(f'  W_{n} AT %{k}{a + OFFSETS[k]} : {"UINT" if k == "QW" else "LINT"};\n' for n, k, a in RELEASE_HOLD_WORDS)
    var_block = var_block + '  (* W3b release hold: hold flags and appended output words. *)\n  W_RHold1, W_RHold2 : BOOL;\n' + decls
    return body, var_block


PSTOP_WORDS = (('PQOn', 'QW', 118), ('PQHeld1', 'QW', 119), ('PQHeld2', 'QW', 120), ('PQHold', 'QW', 121))
PSTOP_HOLD = '    W_PHold := {lit} AND (PsState = 1 OR PsState = 2);  (* W5 planned stop: no charge, CIP start or release *)\n'
PSTOP_DRY_WET = ('  PStopWetHeld : BOOL := TRUE;', '  PStopWetHeld : BOOL := FALSE;')


def planned_stop_fb(fbs):
    """W5: the LineRecipe patches (declared; applied after the W3b patches, active only through PStopHold)."""
    def one(old, new):
        nonlocal fbs
        if fbs.count(old) != 1:
            raise ValueError('W5 planned-stop anchor missing or repeated: ' + old.strip()[:90])
        fbs = fbs.replace(old, new)
    one('    RHeelKg : LREAL := 0.0;  (* W3b: buffer + receiver at the last cool -> release *)\n',
        '    RHeelKg : LREAL := 0.0;  (* W3b: buffer + receiver at the last cool -> release *)\n'
        '    PHeldNow : BOOL := FALSE;  (* W5: at the release point and held by the planned stop this scan *)\n')
    one('    RHold, RMode, RHeldSeen : BOOL;\n', '    RHold, RMode, RHeldSeen : BOOL;\n    PHold : BOOL;\n')
    one('        IF Phase = 0 AND Tn >= StartS AND NOT Hold THEN\n',
        '        IF Phase = 0 AND Tn >= StartS AND NOT Hold AND NOT PHold THEN  (* W5: no charge during a planned stop *)\n')
    one('    IF Phase = 0 THEN\n      Rinse := 1; RinseStartKg := Mix; Enter(ToPhase := 10);\n',
        '    IF Phase = 0 AND NOT PHold THEN  (* W5: no CIP start during a planned stop *)\n      Rinse := 1; RinseStartKg := Mix; Enter(ToPhase := 10);\n')
    one('          IF RHold THEN  (* W3b: the cooled batch waits in the reactor until the receiver has drained *)\n'
        '            RHeldNow := TRUE; RHeldSeen := TRUE;\n          ELSE\n',
        '          IF RHold OR PHold THEN  (* W3b: until the receiver has drained; W5: until the planned stop resumes *)\n'
        '            IF PHold THEN PHeldNow := TRUE; END_IF;\n'
        '            IF RHold THEN RHeldNow := TRUE; RHeldSeen := TRUE; END_IF;\n          ELSE\n')
    # Revision R2: declared before ReleaseHold, in the order of the named arguments of the Scan calls (STruC++ passes a
    # method's named arguments by position).
    one('      ReleaseHold, ReleaseHoldMode : BOOL;\n    END_VAR\n',
        '      PStopHold : BOOL;  (* W5; declared in call order: STruC++ passes named arguments by position *)\n'
        '      ReleaseHold, ReleaseHoldMode : BOOL;\n    END_VAR\n')
    one('    RHold := ReleaseHold; RMode := ReleaseHoldMode; RHeldNow := FALSE;\n',
        '    RHold := ReleaseHold; RMode := ReleaseHoldMode; RHeldNow := FALSE;\n    PHold := PStopHold; PHeldNow := FALSE;\n')
    return fbs


def planned_stop_body(body, var_block, mode, head_quiet=None):
    """W5: the program-body patches. head_quiet: two ST conditions (gate C's head term per line) or None."""
    lit = 'TRUE' if mode else 'FALSE'
    q1, q2 = head_quiet or ('TRUE', 'TRUE')

    def one(old, new):
        nonlocal body
        if body.count(old) != 1:
            raise ValueError('W5 planned-stop anchor missing or repeated: ' + old.strip()[:90])
        body = body.replace(old, new)
    one(RELEASE_HOLD_OFF, RELEASE_HOLD_OFF + PSTOP_HOLD.format(lit=lit))
    one('ReleaseHold := W_RHold1, ReleaseHoldMode := ', 'PStopHold := W_PHold, ReleaseHold := W_RHold1, ReleaseHoldMode := ')
    one('ReleaseHold := W_RHold2, ReleaseHoldMode := ', 'PStopHold := W_PHold, ReleaseHold := W_RHold2, ReleaseHoldMode := ')
    one('    IF W_L1.Overflow OR W_L2.Overflow THEN W_FaultCode := 2; END_IF;\n',
        f'    IF {lit} THEN  (* W5 planned stop: a line is held at wait (1), its release point (8) or done (10), no discharge open *)\n'
        '      W_PHeld1 := 0; W_PHeld2 := 0;\n'
        f'      IF W_PHold AND NOT W_L1.DOpen AND {q1} THEN\n'
        '        IF W_L1.Phase = 0 OR W_L1.Phase = 9 OR W_L1.PHeldNow THEN W_PHeld1 := W_L1.Phase + 1; END_IF;\n'
        '      END_IF;\n'
        f'      IF W_PHold AND NOT W_L2.DOpen AND {q2} THEN\n'
        '        IF W_L2.Phase = 0 OR W_L2.Phase = 9 OR W_L2.PHeldNow THEN W_PHeld2 := W_L2.Phase + 1; END_IF;\n'
        '      END_IF;\n'
        '      PStopWetHeld := W_PHeld1 <> 0 AND W_PHeld2 <> 0;\n'
        '      PStopWetFree := W_PHeld1 = 0 AND W_PHeld2 = 0;\n'
        '    END_IF;\n'
        '    IF W_L1.Overflow OR W_L2.Overflow THEN W_FaultCode := 2; END_IF;\n')
    one('  W_AllDone := BOOL_TO_UINT(W_DoneNow);\n',
        f'  IF {lit} THEN  (* W5 planned stop: appended words, written only when the plan declares the stop *)\n'
        '    W_PQOn := 1; W_PQHeld1 := INT_TO_UINT(W_PHeld1); W_PQHeld2 := INT_TO_UINT(W_PHeld2); W_PQHold := BOOL_TO_UINT(W_PHold);\n'
        '  END_IF;\n'
        '  W_AllDone := BOOL_TO_UINT(W_DoneNow);\n')
    decls = ''.join(f'  W_{n} AT %{k}{a + OFFSETS[k]} : UINT;\n' for n, k, a in PSTOP_WORDS)
    var_block = var_block + '  (* W5 planned stop: hold flag, held codes and appended output words. *)\n  W_PHold : BOOL;\n  W_PHeld1, W_PHeld2 : INT;\n' + decls
    return body, var_block


def plant_dry(text):
    """W5: in a plant program the dry part's wet-held flag starts FALSE (the wet statements write it)."""
    if text.count(PSTOP_DRY_WET[0]) != 1:
        raise ValueError('W5 planned-stop dry anchor missing or repeated')
    return text.replace(*PSTOP_DRY_WET)


def wet_parts(release_hold=False, planned_stop=False, head_quiet=None):
    text = WET.read_text(encoding='utf-8')
    fbs = text[:text.index('PROGRAM WetLineControl')]
    prog = text[text.index('PROGRAM WetLineControl'):text.index('END_PROGRAM')]
    var_block = prog[prog.index('VAR\n') + 4:prog.index('END_VAR')]
    body = prog[prog.index('END_VAR') + len('END_VAR'):]
    names = set()
    for stmt in re.sub(r'\(\*.*?\*\)', '', var_block, flags=re.S).split(';'):
        if ':' not in stmt:
            continue
        lhs = stmt.split(':')[0]
        lhs = re.sub(r'\bAT\s+%\w+', '', lhs)
        names.update(n.strip() for n in lhs.split(',') if n.strip())
    rename = lambda s: re.sub(r'(?<![.\w#%])(' + '|'.join(sorted(names, key=len, reverse=True)) + r')\b', r'W_\1', s)
    shift = lambda s: re.sub(r'%(IW|IL|QW|QL)(\d+)', lambda m: f'%{m.group(1)}{int(m.group(2)) + OFFSETS[m.group(1)]}', s)
    var_block = shift(rename(var_block))
    body = rename(body)
    patches = [
        ('    W_Hold1 := W_L1.Released > 0 AND NOT W_Drained1;\n',
         '    W_Hold1 := FALSE;  (* C1 external dosing: no per-batch downstream hold, as RecipePLC in the coupled cycle *)\n'),
        ('    W_Hold2 := W_L2.Released > 0 AND NOT W_Drained2;\n', '    W_Hold2 := FALSE;\n'),
    ]
    for old, new in patches:
        if body.count(old) != 1:
            raise ValueError('wet patch anchor missing: ' + old.strip())
        body = body.replace(old, new)
    start = body.index('    (* Dosing heads:')
    end = body.index('\n\n    W_Drained1 :=', start)
    body = (body[:start] + '    IF FALSE THEN  (* C1 external dosing: the dry fillers command the heads; sequencers do not run *)\n'
            + body[start:end] + '\n    END_IF;' + body[end:])
    fbs = release_hold_fb(fbs)
    body, var_block = release_hold_body(body, var_block, release_hold)
    fbs = planned_stop_fb(fbs)
    body, var_block = planned_stop_body(body, var_block, planned_stop, head_quiet)
    return fbs, var_block, body, sorted(names)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    text, c, tables, r2c = dry_text(m)
    pstop = ps.from_plan(m['plan'])
    fbs, wet_vars, wet_body, names = wet_parts(planned_stop=pstop is not None)
    text = plant_dry(text).replace('PROGRAM DryLineControl\nVAR\n', fbs + 'PROGRAM PlantControl\nVAR\n' + wet_vars, 1)
    head, tail = text.rsplit('END_PROGRAM', 1)
    text = head + '(* ---------------- wet line: plan P statements, external dosing (phase C1) ---------------- *)\n' + wet_body + 'END_PROGRAM' + tail
    text = text.replace('PROGRAM Main WITH MainTask : DryLineControl;', 'PROGRAM Main WITH MainTask : PlantControl;')
    left = re.findall(r'\{\{\w+\}\}|\$[a-zA-Z0-9_]+\$|\b(?:P?S|CS|FS)#[A-Z_]+', text)
    if left or 'PlantControl;' not in text:
        raise ValueError(f'unresolved placeholders or program name: {left[:5]}')
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding='utf-8', newline='\n')
    plans = {k: gen_cell_plc.plan_hash(dry.run_plan(m[k]) if k == 'plan' else m[k])
             for k in ('robot_transfer_plan', 'unload_plan', 'q502_proof_plan', 'plan', 'capper_plan', 'outbound_plan', 'package')}
    record = {'program_sha256': hashlib.sha256(text.encode()).hexdigest(), 'plan_sha256': plans, 'order_count': m['order_count'],
              'source_manifest': str(a.manifest), 'constants': c, 'r2_constants': r2c, 'wet_offsets': OFFSETS,
              'wet_renamed_variables': names, 'wet_source_sha256': hashlib.sha256(WET.read_bytes()).hexdigest(),
              'external_dosing_patches': ['W_Hold1/W_Hold2 := FALSE', 'dosing-head section inside IF FALSE'],
              'w3b_release_hold': {'mode': False, 'patches': ['LineRecipe ReleaseHold/ReleaseHoldMode, cool -> release gate, planning heel 1.75',
                                   'W_RHold1/W_RHold2 := FALSE', 'appended words inside IF FALSE'],
                                   'appended_words': {n: f'%{k}{a + OFFSETS[k]}' for n, k, a in RELEASE_HOLD_WORDS}},
              'w5_planned_stop': {'mode': pstop is not None, 'key': pstop,
                                  'patches': ['LineRecipe PStopHold: charge, CIP start and cool -> release gated; PHeldNow',
                                              'W_PHold := <mode> AND (PsState = 1 OR PsState = 2)', 'held codes, PStopWetHeld/Free and '
                                              'appended words inside IF <mode>', 'dry PStopWetHeld starts FALSE'],
                                  'appended_words': {n: f'%{k}{a + OFFSETS[k]}' for n, k, a in PSTOP_WORDS}},
              'templates_sha256': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                                   for f in [gen_cell_plc.TEMPLATE, *dry.PARTS, dry.PROGRAM_TEMPLATE, WET]},
              'zone_order': {'inbound': tables[0], 'outbound': tables[3]}}
    CONSTANTS.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: record[k] for k in ('program_sha256', 'wet_source_sha256', 'wet_offsets')}, indent=2))


if __name__ == '__main__':
    main()
