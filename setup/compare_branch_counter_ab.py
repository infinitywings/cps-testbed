"""Apply the frozen Stage 1 A/B thresholds to two counter readbacks.

Offline reader; runs no model. Both inputs come from
setup/analyze_native_branch_counters.py on the same probe/bridge contract.
"""
import argparse
import hashlib
import json
from pathlib import Path

SUPPORT_FACTOR=5.;REFUTE_FACTOR=1.5;CENSOR_S=.5


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def native_stats(probe):
    log=(probe/'owner/native.log').read_text(errors='replace');stats={}
    for key,label in [('steps','steps taken'),('ode_calls','calls of functionODE'),('jacobians','evaluations of jacobian'),
            ('error_test_failures','error test failures'),('convergence_failures','convergence test failures')]:
        line=next((s for s in log.splitlines() if s.strip().endswith(label)),None)
        stats[key]=int(line.split('|')[-1].split()[0]) if line else None
    return stats


def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--baseline-probe',type=Path,required=True);p.add_argument('--candidate-probe',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    paths=[a.baseline/'readback.json',a.candidate/'readback.json',a.baseline_probe/'owner/native.log',a.candidate_probe/'owner/native.log']
    hashes={str(x):sha(x) for x in paths if x.exists()}
    base=json.loads(paths[0].read_text());cand=json.loads(paths[1].read_text())
    report={'baseline':{k:base.get(k) for k in ('total_callbacks','retry_bursts_after_0_07_s','observed_public_time_s','wall_s')},
        'candidate':{k:cand.get(k) for k in ('total_callbacks','retry_bursts_after_0_07_s','observed_public_time_s','wall_s')},
        'baseline_native':native_stats(a.baseline_probe),'candidate_native':native_stats(a.candidate_probe)}
    if cand.get('verdict')=='inconclusive' or (cand.get('observed_public_time_s') or 0)<CENSOR_S:
        report['verdict']='inconclusive'
    else:
        calls=base['total_callbacks']/cand['total_callbacks'];retries=base['retry_bursts_after_0_07_s']/max(cand['retry_bursts_after_0_07_s'],1)
        report.update(callback_reduction_factor=calls,late_retry_reduction_factor=retries,
            thresholds={'support_callbacks_max':base['total_callbacks']/SUPPORT_FACTOR,'support_retries_max':base['retry_bursts_after_0_07_s']/SUPPORT_FACTOR,
                'refute_callbacks_min':base['total_callbacks']/REFUTE_FACTOR})
        if cand['total_callbacks']<=report['thresholds']['support_callbacks_max'] and cand['retry_bursts_after_0_07_s']<=report['thresholds']['support_retries_max']:
            report['verdict']='support'
        elif cand['total_callbacks']>report['thresholds']['refute_callbacks_min']:report['verdict']='refute'
        else:report['verdict']='mixed'
    report.update(input_sha256=hashes,input_bytes_unchanged=all(sha(Path(k))==v for k,v in hashes.items()),
        scope='Idle 1 s solver-work A/B between frozen baseline and smooth-check candidate; not physical admission',whole_testbed_qualified=False)
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(not report['input_bytes_unchanged'])


if __name__=='__main__':main()
