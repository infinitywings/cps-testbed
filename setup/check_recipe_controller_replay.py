"""Open-loop controller regression: drive the current recipe runner with a recorded run's public stream.

A fake native owner serves the recorded rows of `line_res.csv` tick by tick and records every staged payload. If the
current controller and fillers stage exactly the recorded transactions (same tick, same payload) on the recorded rows,
the closed loop would have been identical, so a controller revision is shown to be inert for that programme. No plant
is simulated; the plant's answers are the recorded ones.
"""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path

import setup.run_native_recipe as runner


class RecordedOwner:
    def __init__(self,rows):
        self.rows=rows;self.snapshot=rows[0];self.transactions={};self.native_requests=[];self.staged=[];self.tick=0
        self.process=type('P',(),{'returncode':0})()

    async def open(self):pass

    async def advance_to(self,t):
        self.tick=round(t*10)
        if self.tick>=len(self.rows):raise EOFError('recorded stream ends')
        self.snapshot=self.rows[self.tick];return self.snapshot

    async def stage(self,name,payload):self.staged.append((self.tick,name,dict(payload)))

    async def close(self,graceful=True):pass


def load(path):
    with path.open(newline='') as f:
        rows=[]
        for r in csv.DictReader(f):rows.append({k:(v=='True' if v in ('True','False') else float(v)) for k,v in r.items()})
    return rows


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=json.loads((a.case/'plan.json').read_text());result=json.loads((a.case/'result.json').read_text())
    rows=load(a.case/'line_res.csv');owner=RecordedOwner(rows)
    runner.NativeIOOwner=lambda *x,**k:owner
    replay=dict(plan,horizon_s=min(plan['horizon_s'],(len(rows)-1)/10))
    a.output.mkdir(parents=True,exist_ok=False);asyncio.run(runner.run(Path('.'),Path('.'),a.output,replay))
    recorded=[(round(t['prepared_at_s']*10),t['payload']) for t in sorted(result['transactions'].values(),key=lambda t:t['epoch'])]
    staged=[(tick,payload) for tick,_,payload in owner.staged]
    first=next((k for k,(x,y) in enumerate(zip(staged,recorded)) if x!=y),None)
    report={'case':str(a.case),'recorded_transactions':len(recorded),'staged_transactions':len(staged),
        'identical':staged==recorded,'first_difference_index':first,
        'staged_sha256':hashlib.sha256(json.dumps(staged,sort_keys=True).encode()).hexdigest(),
        'first_difference':None if first is None else {'staged':staged[first],'recorded':recorded[first]},
        'sources_sha256':{n:hashlib.sha256(Path(n).read_bytes()).hexdigest() for n in
            ['setup/run_native_recipe.py','sim/materialflow/recipe_plc.py','sim/materialflow/fill_sequencer.py']},
        'scope':'Open-loop controller regression on recorded public rows; no plant simulation'}
    (a.output/'controller_replay.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='first_difference'},indent=2))


if __name__=='__main__':main()
