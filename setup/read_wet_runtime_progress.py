"""Read the last complete CSV clock of an owned Modelica build; never qualify it."""
import argparse
import json
from pathlib import Path
import re


def main():
    p=argparse.ArgumentParser();p.add_argument('case');a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_]+',a.case):raise ValueError('Explicit simple build directory required')
    root=Path('/opt/cps-modelica/build')/a.case
    result={'case':a.case,'observation_only':True,'physical_outcome':'unknown_until_terminal_independent_audit','csv':[]}
    for path in root.glob('*_res.csv'):
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-8*1024**2))
            tail=stream.read().split(b'\n')
        # Ignore a possibly incomplete last line; sample clocks are first field.
        time=None
        for line in reversed(tail[:-1]):
            try:time=float(line.split(b',',1)[0]);break
            except ValueError:continue
        result['csv'].append({'name':path.name,'observed_bytes':size,'last_complete_simulation_s':time})
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':main()
