"""Freeze complete CSV rows and equation topology for a bounded observation only.

Reading a running producer does not qualify any endpoint or change its state.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('case');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_]+',a.case):raise ValueError('Simple owned build name required')
    out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped observation required')
    runtime=Path('/opt/cps-modelica/build')/a.case
    data=list(runtime.glob('*_res.csv'))
    if len(data)!=1:raise ValueError('Exactly one native CSV required')
    with data[0].open('rb') as stream:
        size=data[0].stat().st_size;snapshot=stream.read(size)
    snapshot=snapshot[:snapshot.rfind(b'\n')+1]
    if not snapshot:raise ValueError('No complete CSV row')
    rows=list(csv.DictReader(io.StringIO(snapshot.decode())))
    rows=[{k:float(v) for k,v in row.items()} for row in rows]
    out.mkdir(parents=True,exist_ok=False)
    with gzip.open(out/'complete_prefix.csv.gz','xb') as stream:stream.write(snapshot)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    supplies=['water','stock'];lanes=['A','B']
    snodes=['raw','pump','header','bypass','suction']
    lnodes=['mix1','mix2','recirculation','circulation','equalizer','suction',
        'waterFeed','stockFeed','toReactor','toBuffer','toReceiver','reactor','buffer','receiver']
    nodes=[s+'.'+n for s in supplies for n in snodes]+[s+'.'+n for s in lanes for n in lnodes]
    pumps=['water.pump','stock.pump','A.recirculation','B.recirculation']
    maximum=[0.,0.,0.];initial=None
    for row in rows:
        totals=[sum(row[n+'.'+f] for n in nodes) for f in ['mass','tracerMass','energy']]
        work=sum(row[n+'.work'] for n in pumps)
        mech=sum(row[n+'.mechanicalExchange'] for n in nodes if n not in pumps)
        if initial is None:initial=(totals,work,mech)
        residual=[totals[0]-initial[0][0],totals[1]-initial[0][1],totals[2]-initial[0][2]-(work-initial[1])-(mech-initial[2])]
        maximum=[max(x,abs(y)) for x,y in zip(maximum,residual)]
    first,last=rows[0],rows[-1]
    selected={k:[first[k],last[k]] for k in first if k in ['time'] or any(k.startswith(s+'.') and
        (k.endswith(('.mass','.temperature','.pressure','.fraction','.actualRPM','.massFlow','.level','.command','.phase')) or k.startswith(s+'.measured')) for s in supplies+lanes)}
    derivatives={k:v for k,v in first.items() if k.startswith('der(') and
        ('m_flows[' in k or '.mediums[' in k or '.mover.vol.' in k)}
    info=list(runtime.glob('*_info.json'));systems=[]
    if len(info)==1:
        tree=json.loads(info[0].read_text())
        for eq in tree.get('equations',[]):
            if 'system' in eq.get('tag','').lower():systems.append(eq)
        (out/'system_equations.json').write_text(json.dumps(systems,indent=2)+'\n')
        (out/'info_top_level_keys.json').write_text(json.dumps({k:type(v).__name__ for k,v in tree.items()},indent=2)+'\n')
    result={'scope':'immutable partial observation only; never full-horizon or whole-factory admission',
        'case':a.case,'observed_source_bytes':size,'complete_prefix_bytes':len(snapshot),
        'complete_prefix_sha256':hashlib.sha256(snapshot).hexdigest(),'rows':len(rows),
        'first_time_s':first['time'],'last_time_s':last['time'],'component_count':len(nodes),
        'max_partial_MTE_residuals_kg_kg_J':maximum,'initial_selected_derivatives':derivatives,
        'selected_first_last_values':selected,'system_equation_count':len(systems),
        'whole_testbed_qualified':False,'terminal_physical_endpoints':None}
    (out/'observation.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['selected_first_last_values','initial_selected_derivatives']},indent=2))


if __name__=='__main__':main()
