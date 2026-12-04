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
from sim.materialflow import dry_io  # noqa: E402

WET = ROOT / 'plc/wet_line/WetLineControl.st'
OUTPUT = ROOT / 'plc/plant/PlantControl.st'
CONSTANTS = ROOT / 'plc/plant/plan_constants.json'
OFFSETS = {'IW': 600, 'IL': 200, 'QW': 400, 'QL': 200}


def dry_text(m):
    """setup/gen_dry_plc.py main(), without writing its files."""
    r2c = gen_cell_plc.constants(m['robot_transfer_plan'], m['unload_plan'], m['q502_proof_plan'], m['order_count'])
    head, plain_vars, body, qout, located = dry.split_r2(gen_cell_plc.render(r2c))
    c, tables = dry.constants(m)
    parts = [dry.substitute(part.read_text(encoding='utf-8'), c) for part in dry.PARTS]
    program = dry.substitute(dry.PROGRAM_TEMPLATE.read_text(encoding='utf-8'), c)
    names = {n for n, _, _ in dry_io.INPUTS}
    program = (program.replace('{{IO_DECLS}}', dry_io.st_declarations()).replace('{{CELL_VARS}}', plain_vars)
               .replace('{{WORKING}}', dry_io.st_working(names)).replace('{{UNPACK}}', dry_io.st_unpack(names))
               .replace('{{CONFIG}}', dry.config_lines(m, tables)).replace('{{CELL_BODY}}', body)
               .replace('{{CELL_QOUT}}', qout + '\n' + dry.cell_copy(located)).replace('{{STATUS_OUT}}', dry.status_lines()))
    return head + '\n'.join(parts) + '\n' + program, c, tables, r2c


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


def wet_parts(release_hold=False):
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
    return fbs, var_block, body, sorted(names)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    text, c, tables, r2c = dry_text(m)
    fbs, wet_vars, wet_body, names = wet_parts()
    text = text.replace('PROGRAM DryLineControl\nVAR\n', fbs + 'PROGRAM PlantControl\nVAR\n' + wet_vars, 1)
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
              'templates_sha256': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                                   for f in [gen_cell_plc.TEMPLATE, *dry.PARTS, dry.PROGRAM_TEMPLATE, WET]},
              'zone_order': {'inbound': tables[0], 'outbound': tables[3]}}
    CONSTANTS.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: record[k] for k in ('program_sha256', 'wet_source_sha256', 'wet_offsets')}, indent=2))


if __name__ == '__main__':
    main()
