"""Print the B000 rows around frame 51722 (smoke_v7) with all fields, to test whether the motion residual is the
origin-vs-centre-of-mass velocity difference of a rotating body."""
import gzip, json, math, sys
from pathlib import Path
F = Path(sys.argv[1]); uid = sys.argv[2]; target = int(sys.argv[3])
rows = {}
with gzip.open(F / 'handling_physics_witnesses.jsonl.gz', 'rt', encoding='utf-8') as f:
    for n, line in enumerate(f, 1):
        if n < target - 1: continue
        if n > target: break
        a = json.loads(line); rows[n] = a['bodies'].get(uid)
        if n == target: print('robot keys', list(a['robot'].keys()))
b0, b1 = rows[target - 1], rows[target]
print('body keys', list(b1.keys()))
for k, v in b1.items():
    if not isinstance(v, (dict, list)) or len(json.dumps(v)) < 300: print(' ', k, v)
m = json.loads((F / 'manifest.json').read_bytes().decode('utf-8-sig'))
dt = m['plan']['physics_dt_s']
print('dt', dt)
d = [x - y for x, y in zip(b1['position_world_m'], b0['position_world_m'])]
print('dp', d, '|dp|', math.dist(d, [0, 0, 0]))
print('v*dt', [v * dt for v in b1['velocity'][:3]])
print('previous velocity', b0['velocity'])
print('orientation previous', b0['orientation_wxyz'], 'now', b1['orientation_wxyz'])
