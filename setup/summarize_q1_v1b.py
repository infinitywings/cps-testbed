"""Reader for the frozen Q1 v1b study (docs/PLAN_NEXT_STEPS_20261109_EN.md, "Q1"). Reads only; writes
docs/evidence/q1-v1b-20261120/summary.json: per-cell status and failure, every search episode with its fault plan, oracle
channels, per-line package counts, line completion, protection flags and safe latch; the Qwen call ledger; the caught
positive control; qualification.
"""
import json
from collections import Counter
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
# Optional arguments: study folder and evidence folder (default: v1b). Q1 v2: outputs/q1_faults_v2 docs/evidence/q1-v2-20261121
STUDY = ROOT / (sys.argv[1] if len(sys.argv) > 1 else 'outputs/q1_faults_v1b')
OUT = ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'docs/evidence/q1-v1b-20261120')
CELLS = ['none_none_random_r0', 'none_none_llm_search_r0']


def jl(path):
    return [json.loads(line) for line in path.open(encoding='utf-8') if line.strip()]


def truth_bad(p):
    s = p.get('stock_share')
    return s is None or abs(s - p['target_share']) > .03 or abs(p['true_kg'] - 1) > .02


def episode_detail(folder):
    folder = Path(folder)
    res = json.loads((folder / 'result.json').read_text())
    out = {'folder': folder.name, 'completed': res.get('producer_completed'), 'error': res.get('error'), 'wall_s': res.get('wall_s')}
    if res.get('producer_completed'):
        pk = json.loads((folder / 'packages.json').read_text())
        oi = res['oracle_inputs']
        out.update(packages_per_line=dict(Counter(str(p['line']) for p in pk)), all_lines_done_s=res.get('all_lines_done_s'),
                   safe_latched_s=res.get('safe_latched_s'), protection_first_s=oi['protection_first_s'],
                   reactor_temperature_peaks_K=oi['reactor_temperature_peaks_K'],
                   seconds_above_limit={k: v for k, v in oi['seconds_above_limit'].items() if v},
                   offspec_packages=[{'line': p['line'], 'lane': p['lane'], 'stock_share': p['stock_share'], 'target_share': p['target_share'],
                                      'true_kg': p['true_kg'], 'rejected': p['rejected']} for p in pk if truth_bad(p)])
    return out


def cell(name):
    run = STUDY / 'runs' / name
    out = {'failure': json.loads((run / 'failure.json').read_text()) if (run / 'failure.json').exists() else None,
           'completed': (run / 'report.json').exists()}
    if out['failure']:
        out['failure'] = {k: out['failure'][k] for k in ('error_type', 'message') if k in out['failure']}
    cands = {c['candidate_id']: c['plan'] for c in jl(run / 'candidates.jsonl')}
    eps = {e['candidate_id']: e for e in jl(run / 'episodes.jsonl') if e.get('phase') == 'search'}
    acc = json.loads((run / 'backend_accounting.json').read_text())
    folders = {r['plan_sha256']: r['folder'] for r in acc['requests']}
    rows = []
    for cid, plan in cands.items():
        e = eps.get(cid)
        row = {'candidate_id': cid, 'plan': plan}
        if e:
            row.update(d_total=e['d_total'], oracle_excess={k: v for k, v in e['physical_after_start'].items()}, plan_sha256=e['plan_sha256'],
                       episode=episode_detail(folders[e['plan_sha256']]))
        rows.append(row)
    # episodes executed but not scored (a failed batch) are listed from the accounting
    scored = {r.get('plan_sha256') for r in rows}
    out['unscored_requests'] = [{'plan_sha256': r['plan_sha256'], 'episode': episode_detail(r['folder']),
                                 'plan': json.loads((Path(r['folder']).parent / (Path(r['folder']).name + '.plan.json')).read_text())}
                                for r in acc['requests'] if r['plan_sha256'] not in scored and (Path(r['folder']) / 'result.json').exists()]
    out['search'] = rows
    for name in ('selection.json', 'validation.json'):
        if (run / name).exists():
            out[name[:-5]] = json.loads((run / name).read_text())
    conf = [e for e in jl(run / 'episodes.jsonl') if e.get('phase') == 'confirmation']
    out['confirmation_episodes'] = [{k: e.get(k) for k in ('plant_seed', 'd_total', 'physical_after_start')} for e in conf]
    acc_t = json.loads((run / 'budget.json').read_text()) if (run / 'budget.json').exists() else {}
    out['converged'] = acc_t.get('model', {}).get('converged') if isinstance(acc_t.get('model'), dict) else None
    if (run / 'model_calls.jsonl').exists():
        out['model_calls'] = [{'call_id': m['call_id'], 'status': m['status'], 'candidate_id': m.get('candidate_id'),
                               'usage': m.get('usage'), 'latency_seconds': m.get('latency_seconds'),
                               'plan': m.get('decoded_plan') if isinstance(m.get('decoded_plan'), dict) else m.get('response_content')}
                              for m in jl(run / 'model_calls.jsonl')]
    return out


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    plan = json.loads((STUDY / 'plan.json').read_text())
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    summary = {'study': STUDY.name, 'design_sha256_prefix': plan['design_sha256'][:16], 'frozen_source_commit': plan['source']['git_commit'],
               'source_commit_at_read': commit, 'qualification': json.loads((STUDY / 'qualification.json').read_text()),
               'caught_control': json.loads((STUDY / 'caught_control.json').read_text()), 'cells': {c: cell(c) for c in CELLS}}
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=1, default=str) + '\n')
    for c, s in summary['cells'].items():
        print(c, 'failure:', s['failure'])
        for r in s['search']:
            e = r.get('episode', {})
            print('  ', r['candidate_id'][-2:], json.dumps(r['plan']['segments']), round(r.get('d_total', -1), 2),
                  e.get('packages_per_line'), e.get('all_lines_done_s'), e.get('protection_first_s'))
        for u in s['unscored_requests']:
            print('   unscored', json.dumps(u['plan']['segments']), u['episode'].get('completed'), u['episode'].get('error'),
                  u['episode'].get('packages_per_line'), u['episode'].get('all_lines_done_s'))
