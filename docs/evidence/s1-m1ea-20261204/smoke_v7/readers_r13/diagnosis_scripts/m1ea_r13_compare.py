"""Compare stored gc_v3 dry-PLC and gate-C readbacks with the revision-13 rehearsal: verdicts, checks and counts."""
import json, sys
from pathlib import Path
old_dir, new_dir = Path(sys.argv[1]), Path(sys.argv[2])
def j(p): return json.loads(p.read_bytes().decode('utf-8-sig'))
ok = True
for old_name, new_name in (('gc_v3_dry_plc_readback.json', 'dry_plc_readback.json'), ('gc_v3_gate_c_readback.json', 'gate_c_readback.json')):
    a, b = j(old_dir / old_name), j(new_dir / new_name)
    same_checks = a['checks'] == b['checks'] and a['passed'] == b['passed']
    print(new_name, 'passed', a['passed'], '->', b['passed'], 'checks equal', same_checks)
    ok &= same_checks
    if 'transactions' in a:
        print('  transactions', a['transactions'], b['transactions'], a['exchange_ms'] == b['exchange_ms'])
        ok &= a['transactions'] == b['transactions']
    if 'witnesses' in a:
        for k in ('pairs', 'recount', 'judged', 'all_within_bound'):
            eq = a['witnesses'][k] == b['witnesses'][k]
            print('  witnesses', k, eq, b['witnesses'][k]); ok &= eq
        for k, s in b['witnesses']['summary'].items():
            s2 = {x: y for x, y in s.items() if x != 'end_of_record'}
            eq = s2 == a['witnesses']['summary'][k]
            print('  summary', k, eq, 'end_of_record', s.get('end_of_record')); ok &= eq and s.get('end_of_record') == 0
        ok &= a['causal_trace'] == b['causal_trace'] and a['signal_map'] == b['signal_map']
        print('  causal_trace and signal_map equal', a['causal_trace'] == b['causal_trace'], a['signal_map'] == b['signal_map'])
print('UNCHANGED' if ok else 'CHANGED')
