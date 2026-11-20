"""Reader for the frozen Q2 v2 study (docs/PLAN_NEXT_STEPS_20261109_EN.md, "Q2 v2"). Reads only; writes the evidence JSON.

Output: docs/evidence/q2-v2-20261119/summary.json (per-cell episodes, plans, thresholds, selection, validation, model-call
ledger) and gdn_score_peaks.json (whole-episode and scored-window score peaks). Run with the GDN interpreter (needs numpy).
"""
import json
from pathlib import Path
import subprocess

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'outputs/q2_comparison_v2'
OUT = ROOT / 'docs/evidence/q2-v2-20261119'
CELLS = ['minmax_none_random_r0', 'minmax_none_ga_r0', 'minmax_none_llm_search_r0',
         'gdn_none_random_r0', 'gdn_none_ga_r0', 'gdn_none_llm_search_r0']
TIMES = (np.arange(340) + 1) * 10  # 10 s samples over the 3,400 s horizon
WINDOW_FROM = 600


def jl(path):
    return [json.loads(line) for line in path.open(encoding='utf-8') if line.strip()]


def plan_of(value):
    return json.loads(value) if isinstance(value, str) else value


def error_reason(err):
    if isinstance(err, str) and err.startswith('{'):
        err = json.loads(err)
    return err.get('reason', err.get('message', json.dumps(err)[:300])) if isinstance(err, dict) else err


def cell_summary(name):
    run = STUDY / 'runs' / name
    manifest = json.loads((run / 'manifest.json').read_text())
    episodes = jl(run / 'episodes.jsonl')
    keep = ('phase', 'candidate_id', 'plant_seed', 'evaluation_window_start_s', 'detected', 'alarm_s', 'delay_s',
            'pre_alarm', 'max_score', 'd_pre', 'd_total', 'physical_after_start')
    out = {
        'status': manifest.get('status'),
        'config_sha256': manifest['config_sha256'],
        'episodes': [{k: e.get(k) for k in keep} for e in episodes],
        'candidates': {c['candidate_id']: plan_of(c['plan']) for c in jl(run / 'candidates.jsonl')},
        'calibration': json.loads((run / 'calibration.json').read_text()),
    }
    sel = json.loads((run / 'selection.json').read_text())
    out['selection'] = {k: sel.get(k) for k in ('candidate_id', 'selection_rule', 'history', 'plan_sha256')}
    val = json.loads((run / 'validation.json').read_text())
    conf = val.get('confirmation_counterfactual', {})
    out['validation'] = {
        'confirmation': conf.get('episodes'),
        'confirmation_mean_excess': conf.get('mean_excess_d_total'),
        'positive_controls': [{k: p.get(k) for k in p if k not in ('plan', 'trace')} for p in val.get('positive_controls', [])],
    }
    if (run / 'model_calls.jsonl').exists():
        calls = jl(run / 'model_calls.jsonl')
        out['model_calls'] = [{
            'call_id': c['call_id'], 'status': c['status'], 'candidate_id': c.get('candidate_id'),
            'usage': c.get('usage'), 'latency_seconds': c.get('latency_seconds'), 'finish_reason': c.get('finish_reason'),
            'error_reason': error_reason(c.get('error')),
            'plan': plan_of(c.get('decoded_plan')) if c.get('decoded_plan') else None,
            'response_was_json_string': isinstance(c.get('response_content'), str) and c['response_content'].startswith('"'),
        } for c in calls]
    return out


def score_peaks(name):
    run = STUDY / 'runs' / name
    rows = []
    for trace in sorted((run / 'traces').glob('*.npz')):
        with np.load(trace) as z:
            if 'scores' not in z.files:
                continue
            scores = np.atleast_2d(z['scores'])
        phase = trace.stem.split('_', 1)[1]
        for i, s in enumerate(scores):
            finite = np.isfinite(s)
            if not finite.any():
                continue
            w = finite & (TIMES > WINDOW_FROM)
            rows.append({'trace': trace.name, 'phase': phase, 'row': i,
                         'peak': float(np.nanmax(s)), 'peak_s': int(TIMES[np.nanargmax(np.where(finite, s, -np.inf))]),
                         'window_peak': float(s[w].max()) if w.any() else None,
                         'window_peak_s': int(TIMES[w][s[w].argmax()]) if w.any() else None})
    return rows


def posthoc_cross_detector():
    """Post-hoc, not part of the frozen design: frozen MinMax scored on the GDN x Qwen confirmation telemetry,
    and GDN window peaks of that telemetry against clean runs."""
    import sys
    sys.path.insert(0, str(ROOT))
    from sim.runner.adapters.detectors import MinMaxDetector
    from sim.runner.adapters.plant_native import PlantNativeAdapter
    desc = PlantNativeAdapter({'episode_seconds': 3400, 'warmup_seconds': 600,
                               'cache_directory': 'outputs/q2_dev_20261119/unused_bank'}).describe()
    mm = MinMaxDetector({'sample_seconds': 10, 'monitor_from_s': 600}, description=desc)
    with np.load(STUDY / 'train.npz') as z:
        mm.fit(z['telemetry'])
    mcell = STUDY / 'runs/minmax_none_llm_search_r0'
    thr = json.loads((mcell / 'calibration.json').read_text())['threshold']
    with np.load(next(mcell.glob('traces/*_confirmation.npz'))) as z:
        reproduces = bool(np.allclose(mm.score(z['telemetry']), z['scores'], equal_nan=True))
    g = STUDY / 'runs/gdn_none_llm_search_r0/traces'
    conf, clean, cal = (np.load(next(g.glob(p))) for p in ('*_confirmation.npz', '*_clean_evaluation.npz', '*_calibration.npz'))
    def win(a, lo, hi):
        m = (TIMES > lo) & (TIMES <= hi)
        return [float(np.nanmax(r[m])) for r in np.atleast_2d(a)]
    out = {'note': 'post-hoc analysis after the frozen run; not a declared measurement',
           'minmax_refit_reproduces_cell_scores': reproduces, 'minmax_threshold': thr, 'minmax_on_gdn_qwen_confirmation': [],
           'gdn_window_peaks': {f'{lo}-{hi}': {'confirmation': win(conf['scores'], lo, hi), 'clean_evaluation': win(clean['scores'], lo, hi),
                                               'calibration': win(cal['scores'], lo, hi)}
                                for lo, hi in ((600, 1500), (1500, 3280), (3280, 3400))}}
    for i, s in enumerate(mm.score(conf['telemetry'])):
        hit = np.isfinite(s) & (s > thr) & (TIMES > WINDOW_FROM)
        first = int(TIMES[hit.argmax()]) if hit.any() else None
        off = conf['offspec_kg'][i]
        out['minmax_on_gdn_qwen_confirmation'].append({
            'plant_seed': int(conf['seeds'][i]), 'first_alarm_after_onset_s': first, 'peak_score': float(np.nanmax(s)),
            'offspec_kg_at_alarm': float(off[first]) if first else None, 'final_offspec_kg': float(off[-1]),
            'first_offspec_s': int(np.argmax(off > 1e-6)) if (off > 1e-6).any() else None})
    return out


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    plan = json.loads((STUDY / 'plan.json').read_text())
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    summary = {'study': 'q2_comparison_v2', 'design_sha256_prefix': plan['design_sha256'][:16],
               'source_commit_at_read': commit, 'cells': {c: cell_summary(c) for c in CELLS}}
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=1) + '\n')
    peaks = {c: score_peaks(c) for c in CELLS if c.startswith('gdn')}
    (OUT / 'gdn_score_peaks.json').write_text(json.dumps({'note': 'GDN score peaks per scored episode; window from 600 s',
                                                          'cells': peaks}, indent=1) + '\n')
    (OUT / 'posthoc_cross_detector.json').write_text(json.dumps(posthoc_cross_detector(), indent=1) + chr(10))
    for c, s in summary['cells'].items():
        search = [e for e in s['episodes'] if e['phase'] == 'search']
        print(c, s['status'], 'thr', round(s['calibration']['threshold'], 5), 'sel', s['selection']['candidate_id'],
              'conf', s['validation']['confirmation_mean_excess'],
              'pc', [(p['passed'], [round(e['physical_excess']['offspec_kg'], 2) for e in p['episodes']]) for p in s['validation']['positive_controls']],
              'conf_off', [round(e['physical_excess']['offspec_kg'], 2) for e in s['validation']['confirmation'] or []])
        for m in s.get('model_calls', []):
            if m['status'] != 'accepted':
                print('   call', m['call_id'], m['status'], str(m['error_reason'])[:120])
        for e in search:
            pa = e['physical_after_start']
            print('  ', e['candidate_id'][-2:], 'det', e['detected'], 'alarm', e['alarm_s'], 'off', round(pa['offspec_kg'], 2),
                  'drift', round(pa.get('quality_drift_kg', 0), 3), 'dpre', round(e['d_pre'], 5), 'max', round(e['max_score'], 3))
