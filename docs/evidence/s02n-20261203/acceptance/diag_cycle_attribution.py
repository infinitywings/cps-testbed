import gzip, json, math, sys
from collections import defaultdict
from pathlib import Path
folder = Path(sys.argv[1])
m = json.loads((folder/'manifest.json').read_text()); r = json.loads((folder/'result.json').read_text())
dt = m['plan']['physics_dt_s']; print('dt', dt)
exit_t = {u: v['tick'] for u, v in (r.get('boundary_removals') or {}).items()}
lid_exit = {v['lid']['lid_id']: v['tick'] for v in (r.get('boundary_removals') or {}).values() if v.get('lid')}
rel = {e['item_id']: e for e in json.loads((folder/'forced_release_events.json').read_text()) if e['event']=='forced_release_start'}
print('release', {u:(e['frame'],e['tick']) for u,e in rel.items()}, 'exits', exit_t)
def rec(p):
    with gzip.open(p,'rt',encoding='utf-8') as s:
        for l in s: yield json.loads(l)
prev = {}; mot = defaultdict(list); jaw = defaultdict(list); pm = 'OPEN'
grip = json.loads((folder/'source'/m['robot_transfer_plan']['gripper_plan']).read_text())
soft = m['q502_proof_plan'] if False else None
for frame,(a,b) in enumerate(zip(rec(folder/'handling_physics_witnesses.jsonl.gz'), rec(folder/'outbound_physics_witnesses.jsonl.gz')),1):
    tick = round(frame*dt*600); raw = a['robot']; lim = raw['tool']['jaw_force_limits_N']
    exp = grip['jaw_open_force_limit_N'] if pm=='OPEN' else (None if pm=='SOFT' else grip['jaw_force_limit_N'])
    if exp is not None and any(abs(v-exp)>1e-6 for v in lim):
        jaw[(pm, round(lim[0],3), raw['tool'].get('hold_locked'))].append(frame)
    if a['command'] and not a['command']['fault']: pm = a['command']['grip_mode']
    for uid, body in {**a['bodies'], **b['items']}.items():
        if uid in exit_t and tick > exit_t[uid]: continue
        if uid in prev and prev[uid][0]==frame-1:
            res = math.dist([x-y for x,y in zip(body['position_world_m'], prev[uid][1]['position_world_m'])],[v*dt for v in body['velocity'][:3]])
            if res >= .002: mot[uid].append((frame, round(res,4)))
        prev[uid] = (frame, body)
print('motion >=2mm by uid:', {u:(len(v), v[0][0], v[-1][0], max(x for _,x in v)) for u,v in mot.items()})
print('jaw mismatches (mode, limit, locked): n, first, last:', {k:(len(v),v[0],v[-1]) for k,v in jaw.items()})
lp, ls = {}, defaultdict(list)
for row in rec(folder/'capper_physics_witnesses.jsonl.gz'):
    f=row['frame']
    for lid, st in row['lid_states'].items():
        if lid in lp and not (lid in lid_exit and round(f*dt*600) > lid_exit[lid]):
            s = math.dist(st['p'], lp[lid])
            if s >= .012: ls[lid].append((f, round(s,4)))
        lp[lid] = st['p']
print('lid steps >=12mm after exemptions:', {k:(len(v), v[0], v[-1]) for k,v in ls.items()})
