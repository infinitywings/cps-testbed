"""Generate plc/plant/PlantControl.st (phase C1): the R4 dry-line program plus plan P's wet program on one runtime.

- The dry part is assembled exactly as setup/gen_dry_plc.py assembles DryLineControl.st (same functions, same inputs).
- The wet part is plc/wet_line/WetLineControl.st (plan P, frozen) lifted verbatim: its function blocks unchanged, its
  program variables prefixed W_, its located I/O shifted to %IW600 / %IL200 / %QW400 / %QL200 (served by the second
  Modbus plugin on port 15206), its statements appended as a second, independent request channel.
- Declared external-dosing patches to the lifted wet statements (the coupled cycle doses from the dry fillers):
  1. the per-batch downstream hold is off (W_Hold1 := FALSE; W_Hold2 := FALSE), as RecipePLC with downstream_hold False;
  2. the dosing-head section (sequencers A1/B1/A2/B2) is wrapped in IF FALSE THEN ... END_IF.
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


def wet_parts():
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
              'templates_sha256': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                                   for f in [gen_cell_plc.TEMPLATE, *dry.PARTS, dry.PROGRAM_TEMPLATE, WET]},
              'zone_order': {'inbound': tables[0], 'outbound': tables[3]}}
    CONSTANTS.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: record[k] for k in ('program_sha256', 'wet_source_sha256', 'wet_offsets')}, indent=2))


if __name__ == '__main__':
    main()
