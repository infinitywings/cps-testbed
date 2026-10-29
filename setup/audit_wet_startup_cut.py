"""Primary-stock reconstruction of a diagnostic cut, never whole-plant admission."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--plan',type=Path,default=Path('configs/design/wet_startup_cuts_v1.json'))
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    reader=Path(__file__).read_bytes();(a.output/'executed_reader.py').write_bytes(reader)
    (a.output/'plan.json').write_bytes(a.plan.read_bytes());plan=json.loads(a.plan.read_text())
    receipt=a.build.with_name(a.build.name+'_bounded_receipt.json');owner=json.loads(receipt.read_text())
    (a.output/'ownership_receipt.json').write_bytes(receipt.read_bytes())
    checks={'ownership_terminal':owner['status']!='running',
            'sources_match':bool(owner['source_sha256']) and all(sha(a.build/Path(n).name)==h for n,h in owner['source_sha256'].items())}
    result={'passed':False,'whole_testbed_qualified':False,'scope':'source_matched_startup_diagnostic_cut_only',
            'outcome':'inconclusive_incomplete_producer','checks':checks,'max_residuals_kg_kg_J':None,
            'final_simulation_s':None,'reader_sha256':hashlib.sha256(reader).hexdigest()}
    if (a.build/'manifest.json').is_file():
        m=json.loads((a.build/'manifest.json').read_text());checks['producer_completed']=m['passed']
        name=m['model'].split('.')[-1];checks['declared_model']=m['model']=='CPSWetDiagnostics.'+name and name in plan['models']
        if m.get('export_mode') in ['FMI2-me','FMI2-cs']:
            checks['producer_completed']=False
            result['outcome']='not_a_physical_run_export_only'
            (a.output/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
            raise SystemExit(1)
        if m['passed']:
            if name=='InventoryRest':nodes=['inventory'];pumps=[]
            elif name=='TransferRest':nodes=['source','reactor','buffer','receiver','toReactor','toBuffer','toReceiver'];pumps=[]
            elif name.startswith('Mix'):nodes=['mix1','mix2','recirculation','circulation','equalizer'];pumps=['recirculation']
            elif name in ['LineBuildingsIdle','LineBuildingsPTIdle']:
                nodes=['line.'+n for n in ['mix1','mix2','recirculation','circulation','equalizer','suction',
                    'waterFeed','stockFeed','toReactor','toBuffer','toReceiver','reactor','buffer','receiver']]
                pumps=['line.recirculation']
            elif name in ['LoopBuildingsIdle','LoopBuildingsPTIdle']:
                nodes=['line.'+n for n in ['mix1','mix2','recirculation','circulation','equalizer','suction']]
                pumps=['line.recirculation']
            elif name=='TransferBuildingsIdle':
                nodes=['line.'+n for n in ['mix2','reactor','buffer','receiver','toReactor','toBuffer','toReceiver']]
                pumps=[]
            else:nodes=['source.raw','source.pump','source.header','source.bypass','feed[1]','feed[2]','receiver[1]','receiver[2]'];pumps=['source.pump']
            if name.endswith(('Suction','PortMomentum','Topology','ReturnMomentum','NativeStates','SuctionStates','OpenBypass','FreeDischarge','PortRe','Equilibrated')):nodes.append('suction' if name.startswith('Mix') else 'source.suction')
            data=a.build/m['artifact'];digest=sha(data);checks['artifact_matches']=digest==m['artifact_sha256']
            maximum=[0.,0.,0.];first=last=None;count=0
            checks.update(finite_positive_stocks=True,physical_trace_bounds=True,actual_command_schedule=True)
            with data.open(newline='') as stream:
                for count,row in enumerate(csv.DictReader(stream),1):
                    v={k:float(x) for k,x in row.items()};t=v['time']
                    totals=[sum(v[f'{n}.{f}'] for n in nodes) for f in ['mass','tracerMass','energy']]
                    mech=sum(v[n+'.mechanicalExchange'] for n in nodes if n not in pumps)
                    work=sum(v[n+'.work'] for n in pumps)
                    if first is None:first=(v,totals,mech,work)
                    residual=[totals[0]-first[1][0],totals[1]-first[1][1],totals[2]-first[1][2]-(mech-first[2])-(work-first[3])]
                    maximum=[max(x,abs(y)) for x,y in zip(maximum,residual)]
                    checks['finite_positive_stocks'] &= all(math.isfinite(x) for x in [t,*totals,mech,work]) and all(v[n+'.mass']>0 for n in nodes)
                    checks['physical_trace_bounds'] &= all(-1e-12<=v[n+'.tracerMass']<=2.1e-6*v[n+'.mass']+1e-12 for n in nodes)
                    if name.startswith('Source'):
                        for key,when,value in [('source.pumpCommand',1,.8),('feed[1].command',2,1),('feed[2].command',10,1)]:
                            checks['actual_command_schedule'] &= abs(t-when)<1e-8 or abs(v[key]-(value if t>=when else 0))<1e-12
                    elif name.startswith('Mix'):checks['actual_command_schedule'] &= v['recirculation.command']==0
                    elif name=='TransferRest':checks['actual_command_schedule'] &= all(v[n+'.command']==0 for n in ['toReactor','toBuffer','toReceiver'])
                    elif name in ['LineBuildingsIdle','LineBuildingsPTIdle']:
                        checks['actual_command_schedule'] &= v['line.phase']==0 and all(v['line.'+n+'.command']==0
                            for n in ['recirculation','waterFeed','stockFeed','toReactor','toBuffer','toReceiver'])
                        checks.setdefault('zero_boundary_transfer',True)
                        checks['zero_boundary_transfer'] &= all(abs(v[n+'.ports[1].m_flow'])<1e-12 for n in ['waterBoundary','stockBoundary'])
                    elif name in ['LoopBuildingsIdle','LoopBuildingsPTIdle','TransferBuildingsIdle']:
                        commands=['recirculation'] if name.startswith('Loop') else ['toReactor','toBuffer','toReceiver']
                        checks['actual_command_schedule'] &= all(v['line.'+n+'.command']==0 for n in commands)
                        sealed=['mix1.ports[1]','mix2.ports[1]','mix2.ports[4]'] if name.startswith('Loop') else ['mix2.ports[1]','mix2.ports[2]','mix2.ports[3]']
                        checks.setdefault('zero_boundary_transfer',True)
                        checks['zero_boundary_transfer'] &= all(abs(v['line.'+n+'.m_flow'])<1e-12 for n in sealed)
                    last=v
            checks['full_declared_horizon']=first is not None and abs(first[0]['time'])<1e-9 and abs(last['time']-plan['simulation_horizon_s'])<1e-7
            limits=[plan[k] for k in ['mass_residual_limit_kg','tracer_residual_limit_kg','energy_residual_limit_J']]
            checks['primary_mass_trace_energy_conservation']=all(v<=lim for v,lim in zip(maximum,limits))
            checks['source_unchanged']=digest==sha(data) and Path(__file__).read_bytes()==reader
            result.update(max_residuals_kg_kg_J=maximum,final_simulation_s=last['time'],rows=count,
                          native_artifact_sha256=digest,outcome='completed_cut',passed=all(checks.values()))
            if name.startswith('Source'):result['receiver_gains_kg']=[last[f'receiver[{i}].mass']-first[0][f'receiver[{i}].mass'] for i in [1,2]]
    (a.output/'readback.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()
