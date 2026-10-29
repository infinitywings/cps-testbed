"""Reconstruct bounded internal-step notifications independently of the controller."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('case',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);reader=Path(__file__).read_bytes()
    (a.output/'executed_reader.py').write_bytes(reader)
    path=a.case/'internal_requests.jsonl';digest=sha(path)
    result=json.loads((a.case/'result.json').read_text()) if (a.case/'result.json').is_file() else {'completed':False}
    plan=json.loads((a.case/'plan.json').read_text())
    limit=plan.get('max_internal_calls',plan['max_cvode_steps'])
    records=[json.loads(line) for line in path.read_text().splitlines()]
    checks={'nonempty':bool(records),'integration_mode':plan['integration_mode'] in ('internal','radau'),
        'reconstructed_counts':True,'bounded_total_work':True,'wire_counts_and_clock':True,'request_times':True}
    previous={'calls':0,'accepted':0,'notifications':0,'resets':0,'time':0.}
    for tick,r in enumerate(records,1):
        m=r['master'];q=m['last_request'];wire=r['wire']
        checks['reconstructed_counts'] &= (m['native_calls_total']-previous['calls']==q['native_calls'] and
            m['native_accepted_steps_total']-previous['accepted']==q['accepted_steps'] and
            m['completed_notifications_total']-previous['notifications']==q['notifications'] and
            m['solver_resets']-previous['resets']==q['events'] and
            q['native_calls']==q['notifications'] and 0<=q['accepted_steps']<=q['native_calls'])
        checks['bounded_total_work'] &= q['completed'] is True and 0<q['native_calls']<=q['work_limit']==limit
        checks['wire_counts_and_clock'] &= (wire['monotonic_time'] is True and wire['notifications']==m['completed_notifications_total']==m['native_calls_total'] and wire['last_time_s']==r['time_s'])
        checks['request_times'] &= (r['tick']==tick and q['start_s']==previous['time'] and
            q['end_s']==r['time_s'] and abs(r['time_s']-tick*.1)<1e-8)
        previous={'calls':m['native_calls_total'],'accepted':m['native_accepted_steps_total'],
            'notifications':m['completed_notifications_total'],'resets':m['solver_resets'],'time':r['time_s']}
    final=result.get('metadata',{}).get('internal_protocol');wire=result.get('callback_wire')
    checks['final_metadata_available']=final is not None and wire is not None
    checks['final_wire_matches']=checks['final_metadata_available'] and wire['notifications']==final['completed_notifications_total'] and wire['monotonic_time'] is True
    checks['final_request_bounded']=final is not None and final['last_request']['native_calls']<=limit
    checks['unchanged_log']=sha(path)==digest and Path(__file__).read_bytes()==reader
    record={'protocol_checks_passed':all(checks.values()),'checks':checks,'completed_public_requests':len(records),
        'completed_prefix_s':previous['time'],'final_protocol':final,'final_wire':wire,
        'full_physical_producer_completed':result['completed'],'full_physical_admission_passed':False,
        'scope':'Observed successful protocol returns and bounded final request only; not physical/reference admission',
        'whole_testbed_qualified':False,'log_sha256':digest,'reader_sha256':hashlib.sha256(reader).hexdigest()}
    (a.output/'readback.json').write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
    print(json.dumps(record,indent=2));raise SystemExit(0 if record['protocol_checks_passed'] else 1)


if __name__=='__main__':main()
