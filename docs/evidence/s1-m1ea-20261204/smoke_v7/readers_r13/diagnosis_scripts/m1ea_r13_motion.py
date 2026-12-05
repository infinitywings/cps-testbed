"""Diagnose continuous_original_body_motion on a stored run: replicate audit_robot_cycle's frame-to-frame residual
|dp - v*dt| per body and report where it exceeds 1 mm (body, frame, tick, owner, neighbouring events)."""
import gzip, heapq, itertools, json, math, sys
from pathlib import Path
F = Path(sys.argv[1])
def load(n): return json.loads((F / n).read_bytes().decode('utf-8-sig'))
def records(n):
    with gzip.open(F / n, 'rt', encoding='utf-8') as f:
        for line in f: yield json.loads(line)
m, r = load('manifest.json'), load('result.json')
dt = m['plan']['physics_dt_s']
exit_ticks = {u: v['tick'] for u, v in (r.get('boundary_removals') or {}).items()}
print('mass mirror pose change', r['maximum_mass_mirror_pose_change_m'])
previous = {}; top = []; over = []; frame = 0
for a, b in zip(records('handling_physics_witnesses.jsonl.gz'), records('outbound_physics_witnesses.jsonl.gz')):
    frame += 1; tick = round(frame * dt * 600); rows = {**a['bodies'], **b['items']}
    for uid, body in rows.items():
        if uid in exit_ticks and tick > exit_ticks[uid]: continue
        if uid in previous and previous[uid][0] == frame - 1:
            delta = [x - y for x, y in zip(body['position_world_m'], previous[uid][1]['position_world_m'])]
            res = math.dist(delta, [v * dt for v in body['velocity'][:3]])
            if res > 1e-3:
                owner = b['physical_items'].get(uid, {}).get('owner')
                over.append((round(res, 6), uid, frame, tick, owner, [round(x, 4) for x in body['position_world_m']],
                             [round(x, 4) for x in previous[uid][1]['position_world_m']], [round(v, 4) for v in body['velocity'][:3]],
                             uid in exit_ticks and tick == exit_ticks[uid]))
        previous[uid] = (frame, body)
print('frames', frame, 'residuals > 1 mm', len(over))
for x in sorted(over, reverse=True)[:25]: print(x)
print('exit ticks', exit_ticks)
