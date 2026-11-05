"""Wall cost per window of simulated time from a run's io_events.jsonl, plus utility branch state at window ends."""
import csv,json,sys
case=sys.argv[1];W=float(sys.argv[2]) if len(sys.argv)>2 else 25.
steps=[(e['time_s'],e['wall_duration_s']) for e in map(json.loads,open(case+'/owner/io_events.jsonl')) if e['event']=='native_step_published']
rows={}
try:
    for r in csv.DictReader(open(case+'/line_res.csv')):
        t=float(r['time'])
        if abs(t/W-round(t/W))<1e-6:rows[round(t/W)]=r
except FileNotFoundError:pass
k=0
while k*W<(steps[-1][0] if steps else 0):
    w=sum(d for t,d in steps if k*W<t<=(k+1)*W+1e-9);r=rows.get(k+1)
    extra=''
    if r:extra=' hotflow '+' '.join('%.2e'%float(r[f'hot.branchFlow[{i}]']) for i in (1,2))
    print('%6.0f-%6.0f s  wall %8.1f s%s'%(k*W,(k+1)*W,w,extra));k+=1
print('total wall %.0f for %.1f s'%(sum(d for _,d in steps),steps[-1][0] if steps else 0))
