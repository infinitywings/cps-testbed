"""Exact-state repeat analysis of passively observed native ODE calls."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import math


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--xml',type=Path);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes());path=a.probe/'owner/rhs_calls.csv';raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    end=raw.rfind(b'\n')+1;rows=list(csv.DictReader(io.StringIO(raw[:end].decode())))
    xfields=[k for k in rows[0] if k.startswith('x')];dfields=['d'+k for k in xfields]
    keyfields=[k for k in rows[0] if k not in dfields];groups={};repeats=0;peak=None;unequal=0
    for index,row in enumerate(rows):
        values={k:float(v) for k,v in row.items()}
        if not all(math.isfinite(v) for v in values.values()):raise ValueError('Nonfinite actual callback capture')
        key=struct.pack('<'+'d'*len(keyfields),*[values[k] for k in keyfields]);derivatives=[values[k] for k in dfields]
        if key not in groups:groups[key]=(index,derivatives);continue
        repeats+=1;first,base=groups[key];differences=[abs(x-y) for x,y in zip(base,derivatives)];difference=max(differences)
        if difference>0:unequal+=1
        if peak is None or difference>peak['absolute_derivative_difference']:
            state=differences.index(difference)
            peak={'absolute_derivative_difference':difference,'state_index':state,'first_call':first,'repeat_call':index,
                'time_s':values['time'],'first_derivative':base[state],'repeat_derivative':derivatives[state],
                'same_state_value':values[xfields[state]],'context':{k:values[k] for k in keyfields if not k.startswith('x')}}
    result={'scope':'Actual native ODE exact-bit state/time/context/input repeats; diagnostic only, no accuracy or full-plant admission',
        'calls':len(rows),'states':len(xfields),'unique_keys':len(groups),'repeat_calls':repeats,'unequal_repeat_derivatives':unequal,
        'peak_repeat_difference':peak,'initialization_or_simulation_modes':sorted({(r['discrete'],r['initial']) for r in rows}),
        'time_range_s':[min(float(r['time']) for r in rows),max(float(r['time']) for r in rows)],
        'raw_sha256':digest,'ignored_incomplete_tail_bytes':len(raw)-end,'raw_bytes_unchanged':hashlib.sha256(path.read_bytes()).hexdigest()==digest,
        'interpretation':'Differences identify observed callback context/history dependence; absence of differences in this finite capture cannot prove universal determinism. No state perturbations or extra evaluations.',
        'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
