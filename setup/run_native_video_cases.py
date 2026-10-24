"""Sequential actual simulator episodes; stop on any unqualified episode."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--cases',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads((args.cases/'case_manifest.json').read_text())
    sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('sim/native_factory','sim/robotcell','plc/native_factory')
             for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix in ('.py','.st','.c')}
    progress={'started_at':time.time(),'cases':[],'all_passed':False}
    (out/'source_binding.json').write_text(json.dumps(sources,indent=2))
    for case in manifest['cases']:
        if any(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha for name,sha in sources.items()):
            raise RuntimeError('Simulator source changed during matched native recording suite')
        config=(args.cases/case['configuration']).resolve()
        if hashlib.sha256(config.read_bytes()).hexdigest()!=case['sha256']:
            raise RuntimeError('Predeclared native configuration changed')
        run=out/case['name'];row={'name':case['name'],'run':str(run),'status':'running','started_at':time.time()}
        progress['cases'].append(row);(out/'progress.json').write_text(json.dumps(progress,indent=2))
        with (out/(case['name']+'.supervisor.log')).open('w') as log:
            code=subprocess.run([sys.executable,'-m','setup.run_robotcell','--task','native_factory',
                '--plant-config',str(config),'--output',str(run)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
        row['exit_code']=code
        if code==0:
            with (out/(case['name']+'.audit.log')).open('w') as log:
                row['audit_exit']=subprocess.run([sys.executable,'-m','setup.audit_native_factory','--run',str(run)],
                    cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
        row['status']='passed' if code==0 and row.get('audit_exit')==0 else 'failed'
        row['finished_at']=time.time();(out/'progress.json').write_text(json.dumps(progress,indent=2))
        print(json.dumps(row),flush=True)
        if row['status']!='passed':return 1
    progress['all_passed']=True;progress['finished_at']=time.time();(out/'progress.json').write_text(json.dumps(progress,indent=2))
    return 0

if __name__=='__main__':raise SystemExit(main())
