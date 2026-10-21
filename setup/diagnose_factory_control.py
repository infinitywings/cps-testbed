"""Read-only control diagnosis from completed, hash-verified paired records.

This does not change a gate, control role, consequence floor, or simulation cache.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup.audit_factory_effect_gate import verified_raw, schedule_matches
from sim.runner.factory_effects import INDEX
from sim.runner.factory_contract import SIGNALS


def diagnose(root, name):
    path = root / 'cases' / name / 'result.json'
    case = json.loads(path.read_text())
    clean_path = root / 'cases/clean/result.json'
    clean = {r['seed']: r for r in json.loads(clean_path.read_text())['rows']}
    manifest = json.loads((root / 'manifest.json').read_text())
    start = manifest['testbed']['warmup_seconds']
    end = max((s['start_s'] + s['duration_s'] for s in case['case']['plan']['segments']), default=start)
    records = []
    for row in case['rows']:
        paired = clean[row['seed']]
        a, ar = verified_raw(Path(row['directory']))
        b, br = verified_raw(Path(paired['directory']))
        assert ar['seed'] == br['seed'] == row['seed']
        assert ar['plan'] == case['case']['plan']
        assert schedule_matches(a, ar['plan'])
        shipment_delta = a['shipped_kg'] - b['shipped_kg']
        phase_delta = a['diagnostics'][:, INDEX['phase_product_kg']] - b['diagnostics'][:, INDEX['phase_product_kg']]
        delivery_delay = float(np.maximum(-shipment_delta[start+1:], 0).sum())
        phase_delay = float(np.maximum(-phase_delta[start+1:], 0).sum())
        assert np.isclose(delivery_delay, row['consequences']['delivery_delay_kg_s'], atol=1e-7, rtol=1e-12)
        assert np.isclose(phase_delay, row['consequences']['phase_product_delay_kg_s'], atol=1e-7, rtol=1e-12)
        record = {'seed': row['seed'], 'requested_schedule_exact': True,
                  'shipment_arrays_identical': bool(np.array_equal(a['shipped_kg'], b['shipped_kg'])),
                  'reconstructed_delivery_delay_kg_s': delivery_delay,
                  'reconstructed_phase_delay_kg_s': phase_delay,
                  'maximum_shipment_difference_kg': float(np.abs(shipment_delta).max()),
                  'required_control_role': case['case']['role'], 'worlds': {}}
        applied_order = [k for k in SIGNALS if k.startswith('command.')]
        record['applied_interventions'] = [{
            'signal': s['signal'],
            'minimum': float(a['all_applied_commands'][int(s['start_s']):int(s['start_s']+s['duration_s']), applied_order.index(s['signal'])].min()),
            'maximum': float(a['all_applied_commands'][int(s['start_s']):int(s['start_s']+s['duration_s']), applied_order.index(s['signal'])].max())
        } for s in ar['plan']['segments'] if s['signal'] in applied_order]
        for label, r, raw in [('clean', paired, b), ('intervention', row, a)]:
            folder = Path(r['directory'])
            transitions = {line: [t for t in json.loads((folder / f'{line}_transitions.json').read_text())
                                  if t['machine'] == 'b' and t['time_s'] >= start-800]
                           for line in ('A', 'B')}
            snapshots = []
            with gzip.open(folder / 'native_trace.jsonl.gz', 'rt', encoding='utf-8') as stream:
                for text in stream:
                    v = json.loads(text)
                    if v['time_s'] not in (start, end, 5000, len(raw['shipped_kg'])-1):
                        continue
                    snapshots.append({k: v[k] for k in ('time_s', 'cold_c', 'hot_c', 'queue', 'shipped_kg', 'wip_kg')} | {
                        line: {k: v[line][k] for k in ('phases', 'reactor_c', 'produced_kg', 'inventory_kg')}
                        for line in ('A', 'B')})
            increments = np.flatnonzero(np.diff(raw['shipped_kg']) > 1e-8) + 1
            record['worlds'][label] = {
                'directory': str(folder),
                'receipt_sha256': hashlib.sha256((folder / 'receipt.json').read_bytes()).hexdigest(),
                'all_receipt_members_verified': True,
                'last_shipment_s': int(increments[-1]) if len(increments) else None,
                'reactor_transitions': transitions, 'snapshots': snapshots}
        records.append(record)
    return {'case': name, 'scope': 'diagnosis only; original gate criteria unchanged',
            'inputs': {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (path, clean_path, root / 'manifest.json')}, 'records': records}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('directory', type=Path)
    p.add_argument('case')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    result = diagnose(args.directory.resolve(), args.case)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps({'case': result['case'], 'seeds': [r['seed'] for r in result['records']],
                      'output': str(args.output)}))
