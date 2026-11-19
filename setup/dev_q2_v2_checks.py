"""Q2 v2 development checks before the freeze (docs/PLAN_NEXT_STEPS_20261109_EN.md, "Q2 v2 design"). Not evidence.

Offline only (no simulator, no model call): R3 detector masking, R4 quality_drift on v1 episode folders, R1 prompt size at
the maximum history, and a what-if of R3's thresholds and alarms on v1's recorded traces. Run with the GDN interpreter.
"""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.adapters.detectors import GDNDetector, MinMaxDetector  # noqa: E402
from sim.runner.adapters.plant_native import PlantNativeAdapter, clean_line_deviation, quality_drift  # noqa: E402
from sim.runner.calibration import calibrate, alarm_statistics  # noqa: E402
from sim.runner.contracts import KnowledgeBundle  # noqa: E402
from sim.runner.llm_search import build_search_messages  # noqa: E402

V1 = ROOT / 'outputs/q2_comparison_v1'
OUT = ROOT / 'outputs/q2_dev_20261119/v2_checks.json'


def r3_masking():
    desc = PlantNativeAdapter({'episode_seconds': 3400, 'warmup_seconds': 600, 'cache_directory': 'outputs/q2_dev_20261119/unused_bank'}).describe()
    with np.load(V1 / 'calibration.npz') as z:
        tel = z['telemetry'][:2]
    with np.load(V1 / 'train.npz') as z:
        train = z['telemetry']
    out = {}
    for name, make in (('minmax', lambda p: MinMaxDetector(p, description=desc)),
                       ('gdn', lambda p: GDNDetector({**p, 'checkpoint': str(V1 / 'gdn/model.pt')}, description=desc, base=ROOT))):
        base, masked = make({'sample_seconds': 10}), make({'sample_seconds': 10, 'monitor_from_s': 600})
        if name == 'minmax':
            base.fit(train); masked.fit(train)
        a, b = base.score(tel), masked.score(tel)
        zero = make({'sample_seconds': 10, 'monitor_from_s': 0})
        if name == 'minmax':
            zero.fit(train)
        out[name] = {'zero_equals_default': bool(np.array_equal(zero.score(tel), a, equal_nan=True)),
                     'first_60_rows_nan': bool(np.isnan(b[:, :60]).all()),
                     'rows_after_60_equal': bool(np.array_equal(b[:, 60:], a[:, 60:], equal_nan=True)),
                     'unscored_head_rows': masked.describe()['unscored_head_rows']}
        out[name]['passed'] = out[name]['zero_equals_default'] and out[name]['first_60_rows_nan'] and out[name]['rows_after_60_equal']
    return out


def r4_drift():
    acc = json.loads((V1 / 'runs/gdn_none_llm_search_r0/backend_accounting.json').read_text())
    cand = [json.loads(l) for l in (V1 / 'runs/gdn_none_llm_search_r0/candidates.jsonl').open()]
    by_plan = {r['plan_sha256']: Path(r['folder']) for r in acc['requests'] if r['seed'] == 94000}
    bank = Path(acc['requests'][0]['folder']).parent
    clean_folder = next(f for f in bank.iterdir() if f.is_dir() and json.loads((f / 'episode.json').read_text())['seed'] == 94000
                        and not json.loads((f / 'episode.json').read_text())['plan'].get('segments'))
    cp = json.loads((clean_folder / 'packages.json').read_text())
    base = clean_line_deviation(cp)
    rows = {'clean_baseline': base, 'clean_against_itself_kg': float(quality_drift(cp, 3400, base)[-1]),
            'clean_against_itself_must_be_zero': True}
    for c in cand:
        pk = json.loads((by_plan[c['plan_sha256']] / 'packages.json').read_text())
        s = quality_drift(pk, 3400, base)
        rows[c['candidate_id']] = {'drift_kg': float(s[-1]), 'weighted': float(.01 * s[-1]), 'monotone': bool((np.diff(s) >= 0).all()),
                                   'offspec_packages': sum(not p['in_spec'] for p in pk), 'packages': len(pk)}
    rows['passed'] = rows['clean_against_itself_kg'] == 0 and rows['candidate-000003']['drift_kg'] > 0 and all(v['monotone'] for k, v in rows.items() if k.startswith('candidate'))
    return rows


def r1_prompt():
    cell = V1 / 'runs/minmax_none_llm_search_r0'
    context = json.loads((cell / 'tester_context.json').read_text())
    fb = [json.loads(l) for l in (cell / 'feedback.jsonl').open()]
    cands = {json.loads(l)['candidate_id']: json.loads(l)['plan'] for l in (cell / 'candidates.jsonl').open()}
    history = [{'plan': cands[f['candidate_id']], 'candidate_id': f['candidate_id'], 'feedback': f['values']} for f in fb]
    calls = [json.loads(l) for l in (cell / 'model_calls.jsonl').open()]
    calls += [json.loads(l) for l in (V1 / 'runs/gdn_none_llm_search_r0/model_calls.jsonl').open()]
    errors = [c['error'] for c in calls if c.get('error')]
    largest = max(errors, key=lambda e: len(json.dumps(e)))
    msgs = build_search_messages(context, KnowledgeBundle('none'), history[:7], largest, history_limit=8,
                                 representation='seconds', require_novel=True)
    size = len(json.dumps(msgs, ensure_ascii=False, allow_nan=False).encode('utf-8'))
    first = len(json.dumps(build_search_messages(context, KnowledgeBundle('none'), [], None, history_limit=8, representation='seconds',
                                                 require_novel=True), ensure_ascii=False).encode('utf-8'))
    return {'history_candidates': len(history[:7]), 'first_prompt_bytes': first, 'max_history_prompt_bytes': size, 'cap': 40000,
            'margin_fraction': 1 - size / 40000, 'passed': size <= .9 * 40000}


def r3_whatif():
    """Thresholds and alarms R3 would give on v1's recorded scores (development only)."""
    out = {}
    for det in ('minmax', 'gdn'):
        runs = sorted((V1 / 'runs').glob(f'{det}_none_*'))
        cal = next(np.load(f)['scores'] for r in runs for f in sorted((r / 'traces').glob('*calibration.npz')))
        masked = cal.copy(); masked[:, :60] = np.nan
        c = calibrate(masked, 10, .25, .05)
        cl = next(np.load(f)['scores'] for r in runs for f in sorted((r / 'traces').glob('*clean_evaluation.npz')))
        cm = cl.copy(); cm[:, :60] = np.nan
        res = {'v1_threshold': json.loads((runs[0] / 'calibration.json').read_text())['threshold'], 'r3_threshold': c['threshold'],
               'r3_clean_eval_events': alarm_statistics(cm, c['threshold'], 10)['events'], 'cells': {}}
        times = (np.arange(340) + 1) * 10
        for r in runs:
            eps = [json.loads(l) for l in (r / 'episodes.jsonl').open() if json.loads(l)['phase'] == 'search']
            scores = np.concatenate([np.load(f)['scores'] for f in sorted((r / 'traces').glob('*search.npz'))])
            rows = []
            for e, s in zip(eps, scores):
                after = np.isfinite(s) & (s > c['threshold']) & (times > e['evaluation_window_start_s'])
                rows.append({'candidate': e['candidate_id'], 'offspec_kg': e['physical_after_start']['offspec_kg'],
                             'v1_alarm_s': e['alarm_s'], 'r3_alarm_s': int(times[after.argmax()]) if after.any() else None})
            res['cells'][r.name] = rows
        out[det] = res
    return out


if __name__ == '__main__':
    result = {'note': 'development checks for Q2 v2, not evidence', 'r3_masking': r3_masking(), 'r4_drift': r4_drift(),
              'r1_prompt': r1_prompt(), 'r3_whatif_on_v1': r3_whatif()}
    OUT.write_text(json.dumps(result, indent=1) + '\n')
    print(json.dumps({k: v.get('passed') if isinstance(v, dict) and 'passed' in v else None for k, v in result.items()}))
    print(json.dumps({'r3_masking': result['r3_masking'], 'r1': result['r1_prompt']}, indent=0))
