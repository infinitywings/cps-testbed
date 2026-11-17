"""Generate plc/plant_c3/PlantControl.st (phase C3): the C2 plant program with its state retained.

SUPERSEDED, kept as the record (17 November): the pinned OpenPLC v4 runtime restores every retained leaf through its
128-entry debug-write queue and drops the rest, so it cannot restore this program (dev_plc_restart_v2..v4). C3 uses the
C2 build unchanged and recovers the PLC by journal re-execution (sim/materialflow/plc_restart.py).

Declared transform (docs/PLAN_NEXT_STEPS_20261109_EN.md, C3 design and its 17 November revision), nothing else:
1. The program's VAR block becomes VAR RETAIN for every non-located variable (function-block instances included; their
   members inherit). OpenPLC v4 restores retained LOCATED words through its debug-write queue (128 entries per cycle) and
   drops the rest (dev_plc_restart_v2/v3: the dry Ack was lost), so no located word is retained:
2. every located output `X AT %Q..` becomes a retained internal `X` (same type) plus a non-retained located `X__Q AT %Q..`,
   and `X__Q := X;` for all of them is appended at the end of the program body, every scan (the image the runtime
   publishes at cycle end is the same as before);
3. located inputs stay located and are not retained (they are written by the driver every transaction);
4. the two request gates also require a nonzero request (`Req_1 <> 0`, `W_Req <> 0`): the drivers' sequences run
   1..65535, never 0, and a restarted runtime's input image is 0 until the driver writes.
The generator refuses to write unless the C2 source has its frozen hash and every anchor occurs exactly once.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'plc/plant_c2/PlantControl.st'
SOURCE_SHA256 = '08417308beaf182dca83fa29eefd45aea5cbe27eda872e967d704e1a3a48cd02'
OUTPUT = ROOT / 'plc/plant_c3/PlantControl.st'
DECL = re.compile(r'([A-Za-z_][A-Za-z_0-9]*) AT (%[IQ][WL]\d+) : ([A-Z]+);')
GATES = [('IF Req_1 <> AckVal THEN\n', 'IF Req_1 <> 0 AND Req_1 <> AckVal THEN\n'),
         ('IF W_Req <> W_Ack THEN\n', 'IF W_Req <> 0 AND W_Req <> W_Ack THEN\n')]


def transform(text):
    head, rest = text.split('PROGRAM PlantControl\nVAR\n', 1)
    block, body = rest.split('END_VAR\n', 1)
    if text.count('PROGRAM PlantControl\nVAR\n') != 1 or 'END_PROGRAM\n' not in body:
        raise SystemExit('Program anchors missing or ambiguous')
    located, outputs = [], []

    def lift(m):
        name, addr, typ = m.groups()
        if addr.startswith('%Q'):
            outputs.append(name)
            located.append(f'  {name}__Q AT {addr} : {typ};')
            return f'{name} : {typ};'
        located.append(f'  {name} AT {addr} : {typ};')
        return ''

    retained = DECL.sub(lift, block)
    retained = '\n'.join(line for line in retained.split('\n') if line.strip() not in ('', ';')) + '\n'
    if 'AT %' in retained or len(located) != text.count(' AT %', len(head), len(head) + len(block) + 30):
        raise SystemExit('Located declarations not all lifted')
    for old, new in GATES:
        if body.count(old) != 1:
            raise SystemExit('Request gate anchor missing or ambiguous: ' + old.strip())
        body = body.replace(old, new)
    end = body.rindex('END_PROGRAM\n')
    copies = '(* C3: retained internal outputs to their located words, every scan. *)\n' + \
        ''.join(f'{n}__Q := {n};\n' for n in outputs)
    body = body[:end] + copies + body[end:]
    return (head + 'PROGRAM PlantControl\nVAR RETAIN\n' + retained + 'END_VAR\nVAR\n' + '\n'.join(located) + '\nEND_VAR\n' + body,
            len(outputs), len(located) - len(outputs))


def main():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise SystemExit('C2 plant source differs from its frozen hash')
    out, n_out, n_in = transform(raw.decode())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(out.encode())
    shutil.copyfile(ROOT / 'plc/plant_c2/plan_constants.json', ROOT / 'plc/plant_c3/plan_constants.json')
    print(OUTPUT, hashlib.sha256(out.encode()).hexdigest(), 'outputs', n_out, 'inputs', n_in)


if __name__ == '__main__':
    main()
