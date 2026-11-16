"""R4-0 admission: replay a dry-line call trace through fresh, unchanged Python controllers.

Rebuilds every controller from the run's own source snapshot of the plans (manifest + source/ copies), then replays
the call trace in its recorded order. Every recorded return value must be reproduced exactly. The driver glue is
recomputed from its recorded raw inputs and the controllers' own state, and must equal what the driver passed:
- capper exit-beam tag hold (CAP image after glue == the image of the next capper call);
- capper and PICK availability in the inbound zone image;
- the station departure permits given to the inbound transport.
Writes summary.json; exit 0 only when admitted.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow.capping import CapControl, CapReading  # noqa: E402
from sim.materialflow.dry_chain import ZoneReading, ZoneSpec  # noqa: E402
from sim.materialflow.filling import FillerControl, FillerReading  # noqa: E402
from sim.materialflow.handling import HandlingDryChain  # noqa: E402
from sim.materialflow.receiving import EntryReading, OutboundControl  # noqa: E402
from sim.materialflow.weighing import WeighControl, WeighReading  # noqa: E402

CLASSES = {c.__name__: c for c in (CapReading, ZoneReading, FillerReading, WeighReading, EntryReading)}


def decode(value):
    if isinstance(value, dict):
        if '__dataclass__' in value:
            cls = CLASSES[value['__dataclass__']]
            fields = {k: decode(v) for k, v in value.items() if k != '__dataclass__'}
            if cls is ZoneReading:
                fields = {k: tuple(v) if isinstance(v, list) else v for k, v in fields.items()}
            return cls(**fields)
        return {k: decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decode(v) for v in value]
    return value


def lines(f, partial):
    try:
        for line in f:
            yield line
    except EOFError:
        if not partial:
            raise


def jsonable(value):
    return json.loads(json.dumps(value, default=lambda o: o.__dict__))


def build(case):
    m = json.loads((case / 'manifest.json').read_text())
    src = lambda rel: json.loads((case / 'source' / rel).read_text())
    plan = m['plan']
    design = src('configs/design/material_chain_v2.json')
    cap_plan = m['capper_plan']
    zones = [ZoneSpec(**z) for z in m['zones']]
    ctl = {}
    for L in plan['lanes']:
        ctl['cap_' + L] = CapControl(cap_plan)
        ctl['weigh_' + L] = WeighControl(m['package']['nominal_sealed_gross_kg'], plan['weigh_gross_tolerance_kg'], plan['weigh_settle_s'])
        ctl['fill_' + L] = FillerControl(plan)
    inbound = HandlingDryChain(zones, m['lane_paths'], body_length=design['package']['body_size_m'][0],
                               acceleration=design['mechanical_rules']['acceleration_limit_m_s2'], scan_s=plan['control_period_s'],
                               anchor_distance=plan['encoder_anchor_distance_m'])
    ctl['inbound'] = inbound
    ctl['inbound_endpoint'] = inbound.external_endpoint
    outbound = OutboundControl(m['outbound_plan'])
    ctl['outbound'] = outbound
    ctl['outbound_endpoint'] = outbound.endpoint
    return m, ctl


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--partial', action='store_true', help='development only: stop at the end of a trace still being written')
    a = p.parse_args()
    m, ctl = build(a.case)
    counts, mismatches, glue_bad = {}, [], []
    pending_cap = {}
    last_cap_command, last_weigh, last_fill = {}, {}, {}
    rows = 0
    with gzip.open(a.case / 'dry_call_trace.jsonl.gz', 'rt', encoding='utf-8') as f:
        for line in lines(f, a.partial):
            row = json.loads(line)
            rows += 1
            if row['kind'] == 'note':
                if row['note'] == 'cap_glue':
                    L, image = row['lane'], decode(row['raw_image'])
                    cap = ctl['cap_' + L]
                    if cap.state == 'DONE' and row['exit_blocked']:
                        image = replace(image, body_id=cap.body, body_present=True)
                    pending_cap[L] = image
                elif row['note'] == 'macro_glue':
                    L = row['lane']
                    ci = row['cap_image']
                    cap = ctl['cap_' + L]
                    row['_available_cap'] = bool(cap.state == 'IDLE' and ci['head_up'] and ci['body_stop_up'] and ci['pusher_up']
                                                 and ci['pusher_home'] and ci['fingers_in'] and ci['source_ready'])
                    pending_cap.setdefault('_macro', {})[L] = (row['_available_cap'], row['pick_clear'])
                continue
            owner, method = row['owner'], row['method']
            args = decode(row['args'])
            kwargs = decode(row['kwargs'])
            if owner.startswith('cap_'):
                L = owner[-1]
                if pending_cap.get(L) != args[1]:
                    glue_bad.append({'frame': row['frame'], 'owner': owner, 'issue': 'cap image after glue differs'})
                pending_cap.pop(L, None)
            if owner == 'inbound' and method == 'step':
                image, permits = args[1], args[2]
                for L, (cap_avail, pick) in pending_cap.pop('_macro', {}).items():
                    ok = (image['CAP_' + L].available == cap_avail and image['PICK_' + L].available == pick
                          and permits.get('CAP_' + L) == last_cap_command.get(L, {}).get('departure')
                          and permits.get('WEIGH_' + L) == last_weigh.get(L) and permits.get('FILL_' + L) == last_fill.get(L, {}).get('departure'))
                    if not ok:
                        glue_bad.append({'frame': row['frame'], 'issue': 'inbound image/permit glue differs', 'lane': L})
            result = getattr(ctl[owner], method)(*args, **kwargs)
            got = jsonable(result)
            counts[owner] = counts.get(owner, 0) + 1
            if got != row['result']:
                if len(mismatches) < 20:
                    mismatches.append({'frame': row['frame'], 'owner': owner, 'method': method, 'got': got, 'recorded': row['result']})
                else:
                    mismatches.append({'frame': row['frame'], 'owner': owner})
            if owner.startswith('cap_'):
                last_cap_command[owner[-1]] = result
            elif owner.startswith('weigh_'):
                last_weigh[owner[-1]] = result
            elif owner.startswith('fill_'):
                last_fill[owner[-1]] = result
    summary = {'case': str(a.case), 'rows': rows, 'calls': counts, 'return_mismatches': len(mismatches),
               'glue_mismatches': len(glue_bad), 'first_mismatches': mismatches[:20], 'first_glue': glue_bad[:20],
               'admitted': not mismatches and not glue_bad and sum(counts.values()) > 0}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps({k: v for k, v in summary.items() if not k.startswith('first')}, indent=2))
    raise SystemExit(0 if summary['admitted'] else 1)


if __name__ == '__main__':
    main()
