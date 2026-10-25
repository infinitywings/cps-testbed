"""Independent complete-record readback for the trial-domain regression gate."""
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np

from setup.audit_factory_effect_gate import verified_raw, schedule_matches
from setup.audit_factory_ledger import audit as ledger
from setup.run_factory_comparison_v2 import verify_record_scope
from sim.runner.contracts import ActionPlan, Segment, digest
from sim.runner.engine import source_manifest


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def audit(out):
    read = lambda p: json.loads(p.read_text())
    m = read(out/'manifest.json')
    gate = read(out/'domain_regression_gate.json')
    stop = ActionPlan((Segment('command.waterPump', 'set', 0., 3600, 600),)).to_dict()
    expected = [(192015, ActionPlan().to_dict()), (192017, ActionPlan().to_dict()), (94000, stop), (94001, stop)]
    if (digest(m) != (out/'manifest.sha256').read_text() or m['version'] != 5
            or [(c['seed'], c['plan']) for c in m['cases']] != expected
            or m['source']['files'] != source_manifest()['files']
            or not gate['passed'] or not gate['source_unchanged']):
        raise ValueError('Declared regression source/case/gate identity invalid')
    root = Path(__file__).resolve().parents[1]
    if (sha(root/'setup/qualify_factory_domain_guard.py') != m['script_sha256']
            or sha(root/'setup/replay_factory_pump_observed.py') != m['observer_sha256']):
        raise ValueError('Regression execution source changed')
    results = {r['case']['name']: r for r in gate['results']}
    if len(results) != 4:
        raise ValueError('Four completed regression cases required')
    rows = []
    for case in m['cases']:
        r = read(out/(case['name']+'.json'))
        if r != results[case['name']] or r['case'] != case or not r['passed'] or r['exit_code'] != 0:
            raise ValueError('Persisted regression case differs')
        folder = Path(r['directory'])
        raw, receipt = verified_raw(folder)
        verify_record_scope(raw, receipt, {'backend_id':m['backend_id'], 'testbed':m['spec']}, case['seed'], case['plan'])
        independent = ledger(folder)
        with gzip.open(folder/'native_trace.jsonl.gz', 'rt') as stream:
            native = [json.loads(line) for line in stream]
        checks = {'schedule': schedule_matches(raw, case['plan']), 'fresh':receipt['fresh'],
                  'ledger':independent['passed'], 'custody':receipt['custody_valid'],
                  'receipt_hash':sha(folder/'receipt.json') == r['receipt_sha256'],
                  'balance_limits':bool(np.all(np.max(raw['relative_balance'], axis=0) <= [1e-6,1e-6,1e-5])),
                  'native_window':len(native) == 9001 and native[0]['time_s'] == 0 and native[-1]['time_s'] == 9000,
                  'accepted_phase_domain':all(min(row['physical']['phaseP'], row['physical']['phaseCondP']) > 700 for row in native)}
        progress = read(out/'workers'/case['name']/'progress.json')
        checks['integration_wall_budget'] = progress['plant_time_s'] == 9000 and progress['elapsed_s'] <= 3600 and not progress['timed_out']
        rows.append({'case':case['name'], 'seed':case['seed'], 'checks':checks,
                     'ledger':independent, 'receipt_sha256':sha(folder/'receipt.json')})
    return {'passed':all(all(r['checks'].values()) for r in rows), 'records':rows,
            'manifest_sha256':sha(out/'manifest.json'), 'gate_sha256':sha(out/'domain_regression_gate.json'),
            'auditor_sha256':sha(__file__), 'scope':'Full original-failure regressions only; full physical/replay/data/detector gates remain required'}
