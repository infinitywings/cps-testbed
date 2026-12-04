"""F1-RH release-hold reader (docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md, "Acceptance criteria", item 2).

Reads an F1-RH run (setup/run_native_recipe.py --release-hold) after the frozen F1 reader (setup/audit_native_line_filling.py)
has read it, against the campaign plan it is to admit, and writes <output>/gate.json: the --native-line-gate of a
release-hold plan. The gate carries the F1 reader's verdict fields unchanged (filling_gate_passed, inputs_unchanged
re-checked now) and its own release_hold_gate_passed. The F1 reader's input hashes stay its own; this reader hashes the
readback and the case files again.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sim.materialflow import f1_release_hold, s1_campaign  # noqa: E402
from sim.materialflow.recipe_plc import RECIPES  # noqa: E402

HELD_TRANSFER_LIMIT_KG = 1e-9


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve(name):
    p = Path(name)
    return p if p.is_absolute() else ROOT / p


def buffer_rows(path, lines):
    """time and line[i].toBuffer.transferredMass only (the full table is about 70,000 x 388)."""
    with Path(path).open(newline='') as stream:
        reader = csv.reader(stream)
        head = next(reader)
        keys = ['time'] + [f'line[{i}].toBuffer.transferredMass' for i in lines]
        idx = [head.index(k) for k in keys]
        return [dict(zip(keys, (row[j] for j in idx))) for row in reader]


def first_after_changeover(readback, evidence):
    """Report only: the first package of each head after each later batch's release, its share and deviation."""
    out = []
    for i, rows in evidence.items():
        for row in rows:
            if 'released_s' not in row:
                continue
            for lane in ('A', 'B'):
                pk = [p for p in readback.get('packages', []) if p['line'] == i and p['lane'] == lane and p['start_s'] >= row['released_s']]
                if pk:
                    p = min(pk, key=lambda x: x['start_s'])
                    target = RECIPES[row['recipe']]['stock_share']
                    out.append({'line': i, 'lane': lane, 'recipe': row['recipe'], 'package': p.get('package'), 'start_s': p['start_s'],
                                'stock_share': p['stock_share'], 'recipe_share': target,
                                'deviation': None if p['stock_share'] is None else p['stock_share'] - target, 'passed': p.get('passed')})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True, help='F1-RH run folder (plan.json, result.json, line_res.csv)')
    ap.add_argument('--readback', required=True, help='readback.json of setup/audit_native_line_filling.py on that run')
    ap.add_argument('--plan', required=True, help='the campaign plan the gate is to admit')
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    (out / 'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    case = Path(a.case)
    names = {'readback': a.readback, 'plan': (case / 'plan.json').as_posix(), 'result': (case / 'result.json').as_posix(),
             'rows': (case / 'line_res.csv').as_posix()}
    hashes = {names[k]: sha(resolve(names[k])) for k in ('readback', 'plan', 'result', 'rows')}
    readback = json.loads(resolve(a.readback).read_text())
    f1_plan = json.loads(resolve(names['plan']).read_text())
    result = json.loads(resolve(names['result']).read_text())
    campaign = json.loads(resolve(a.plan).read_text())

    # The F1 reader's own record of the case files must equal the files read here.
    recorded = {Path(k).as_posix(): v for k, v in readback.get('input_sha256', {}).items()}
    case_hashes_match = all(recorded.get(names[k]) == hashes[names[k]] for k in ('result', 'rows'))
    inputs_unchanged = bool(readback.get('inputs_unchanged')) and case_hashes_match

    plan_problems = s1_campaign.check_f1_release_hold_plan(campaign, f1_plan)
    stale = [n for n in s1_campaign.F1_PINNED_SOURCES
             if not s1_campaign.source_matches(ROOT / n, f1_plan.get('source_sha256', {}).get(n, ''))]
    evidence, log_problems = s1_campaign.f1_release_hold_log(f1_plan, result.get('controller_log', []))
    lines = sorted(evidence)
    rows = buffer_rows(resolve(names['rows']), lines)
    held = []
    for i in lines:
        for row in evidence[i]:
            if 'released_s' in row:
                dm = f1_release_hold.held_transfer(rows, i, row['held_s'], row['released_s'])
                row['reactor_to_buffer_while_held_kg'] = dm
                held.append(dm is not None and dm <= HELD_TRANSFER_LIMIT_KG)
            else:
                held.append(False)
    checks = {
        'filling_gate_passed': readback.get('filling_gate_passed') is True,
        'inputs_unchanged': inputs_unchanged,
        'plan_matches_campaign': not plan_problems,
        'pinned_sources_current': not stale,
        'hold_log_evidence': not log_problems,
        'no_reactor_to_buffer_while_held': bool(held) and all(held),
    }
    passed = all(checks.values())
    gate = {'declaration': s1_campaign.F1_RELEASE_HOLD_DECLARATION, 'release_hold_gate_passed': passed,
            'filling_gate_passed': readback.get('filling_gate_passed') is True, 'inputs_unchanged': inputs_unchanged,
            'release_hold': f1_plan.get('release_hold'), 'campaign_plan': campaign.get('id'), 'checks': checks,
            'problems': {'plan': plan_problems, 'stale_pinned_sources': stale, 'log': log_problems},
            'lines': {str(i): evidence[i] for i in lines},
            'report_only': {'first_package_after_changeover': first_after_changeover(readback, evidence),
                            'release_hold_summary': result.get('release_hold'), 'filling_pace': f1_plan.get('filling_pace')},
            'scope': 'F1-RH: the release-hold controller mode on the native plant under the F1 reader; not a coupled run, '
                     'no PLC, no robot cell, no Isaac, no whole-testbed gate',
            'whole_testbed_qualified': False, 'input_sha256': hashes}
    (out / 'gate.json').write_text(json.dumps(gate, indent=2, allow_nan=False, default=str) + '\n')
    print(json.dumps({k: gate[k] for k in ('release_hold_gate_passed', 'filling_gate_passed', 'inputs_unchanged', 'checks', 'problems')}, indent=2))


if __name__ == '__main__':
    main()
