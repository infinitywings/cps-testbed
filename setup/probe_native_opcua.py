"""Bounded step/read probe of the exact native DASSL source executable.

Run using the separate OPC UA client environment. Only owned simulation-control
nodes are written; physical states, parameters and plant inputs are not changed.
"""
import argparse
import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
MODEL='CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated'


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def owns_listener(pid,port):
    sockets=set()
    try:
        for path in (Path('/proc')/str(pid)/'fd').iterdir():
            try:
                value=os.readlink(path)
                if value.startswith('socket:['):sockets.add(value[8:-1])
            except OSError:pass
        for name in ['tcp','tcp6']:
            for line in (Path('/proc/net')/name).read_text().splitlines()[1:]:
                fields=line.split()
                if fields[3]=='0A' and int(fields[1].rsplit(':',1)[1],16)==port and fields[9] in sockets:return True
    except OSError:return False
    return False


async def conversation(out,process,full_source,event_phases):
    from asyncua import Client
    client=Client('opc.tcp://127.0.0.1:4841',timeout=4)
    connected=False;started=time.monotonic();last_error=None
    while time.monotonic()-started<25:
        if process.poll() is not None:raise RuntimeError('Native server exited before connection')
        if not owns_listener(process.pid,4841):await asyncio.sleep(.1);continue
        try:
            await client.connect();connected=True;break
        except (ConnectionError,OSError,asyncio.TimeoutError) as exc:
            last_error=repr(exc);await asyncio.sleep(.1)
    if not connected:raise RuntimeError('Local native server not ready: '+str(last_error))
    try:
        if process.poll() is not None or not owns_listener(process.pid,4841):raise RuntimeError('Connected port is not owned by this simulation')
        objects=client.nodes.objects
        control={name:await objects.get_child(['1:OpenModelica.'+name]) for name in
            ['step','run','realTimeScalingFactor','enableStopTime','terminate']}
        fields=['time','source.raw.mass','source.pump.mass','source.header.mass','source.bypass.mass',
            'source.suction.mass','feed[1].mass','feed[2].mass','receiver[1].mass','receiver[2].mass',
            'source.pressure','source.pump.pressure','source.pumpCommand','feed[1].command','feed[2].command']
        if full_source:
            stocks=['source.'+n for n in ['raw','pump','header','bypass','suction']]+['feed[1]','feed[2]','receiver[1]','receiver[2]']
            fields=['time']+[n+'.'+f for n in stocks for f in ['mass','tracerMass','energy']]
            fields+=[n+'.mechanicalExchange' for n in stocks if n!='source.pump']
            fields+=['source.pump.work','source.pressure','source.pump.pressure','source.pump.actualRPM','source.pumpCommand','source.bypass.massFlow']
            fields+=[f'feed[{i}].{f}' for i in [1,2] for f in ['command','massFlow','transferredMass','transferredTracer','transferredEnthalpy']]
        nodes=[await objects.get_child(['1:'+name]) for name in fields]
        (out/'nodes.json').write_text(json.dumps({'fields':dict(zip(fields,[n.nodeid.to_string() for n in nodes])),
            'controls':{k:v.nodeid.to_string() for k,v in control.items()}},indent=2)+'\n')
        await control['run'].write_value(False)
        await control['realTimeScalingFactor'].write_value(0.)
        await control['enableStopTime'].write_value(True)
        async def snapshot():return dict(zip(fields,await client.read_values(nodes)))
        first=await snapshot();rows=[{'sequence':0,**first}]
        from sim.processnet.native_clock import NativeStepClock
        clock=NativeStepClock(first,scheduled_events=[1.,2.,10.] if event_phases else [])
        with (out/'snapshots.jsonl').open('x',buffering=1) as stream,(out/'source_res.csv').open('x',newline='',buffering=1) as csv_stream:
            writer=csv.DictWriter(csv_stream,fieldnames=fields);writer.writeheader();writer.writerow(first)
            stream.write(json.dumps(rows[0],allow_nan=False)+'\n')
            native_sequence=0
            async def take_step(target,phase):
                nonlocal native_sequence
                await control['step'].write_value(True);deadline=time.monotonic()+25
                while True:
                    if process.poll() is not None:raise RuntimeError('Server exited during a requested step')
                    if not await control['step'].read_value():break
                    if time.monotonic()>deadline:raise TimeoutError('Native step did not acknowledge')
                    await asyncio.sleep(.002)
                row=await snapshot();native_sequence+=1
                await asyncio.sleep(.03)
                paused_time=await nodes[0].read_value()
                if paused_time!=row['time']:raise RuntimeError('Native clock advanced without a new step request')
                stream.write(json.dumps({'native_sequence':native_sequence,'target_s':target,'phase':phase,**row},allow_nan=False)+'\n')
                return row
            for sequence in range(1,201 if full_source else 6):
                row={'sequence':sequence,**await clock.advance_to(sequence*.1,take_step)}
                rows.append(row)
                writer.writerow({k:row[k] for k in fields})
                if full_source and abs(row['time']-sequence*.1)>1e-8:raise RuntimeError('Native source left the fixed observation grid')
                (out/'progress.json').write_text(json.dumps({'sequence':sequence,'sim_s':row['time']})+'\n')
        await control['terminate'].write_value(True);await control['step'].write_value(True)
        return {'step_read_probe_completed':True,'rows':len(rows),'observed_times':[r['time'] for r in rows],
            'fixed_0_1_second_step_contract':all(abs(rows[i]['time']-rows[i-1]['time']-.1)<1e-8 for i in range(1,len(rows))),
            'full_source_producer_completed':full_source and len(rows)==201 and abs(rows[-1]['time']-20)<1e-8,
            'native_requests':clock.total_requests,'declared_event_requests':clock.phase_requests,
            'scope':'Native source transport/20s producer only; independent physical/reference admission still required' if full_source else
                'Five step/read requests only; no full20s source, actuation, PLC/ROS2 or factory admission'}
    finally:
        await asyncio.wait_for(client.disconnect(),5)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--wall-seconds',type=int,default=90)
    p.add_argument('--full-source',action='store_true');p.add_argument('--scheduled-event-phases',action='store_true');a=p.parse_args()
    if a.scheduled_event_phases and not a.full_source:p.error('Scheduled event phases are scoped to the full source calibration')
    out=a.output.resolve();reference=ROOT/'outputs/wet_transient_diagnosis_20261029/native_water_tight_v1'
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or not 30<=a.wall_seconds<=180:raise ValueError('Fresh bounded project output required')
    ref=json.loads((reference/'manifest.json').read_text())
    if not ref['passed'] or ref['model']!=MODEL:raise ValueError('Qualified exact native source required')
    with socket.socket() as check:
        if check.connect_ex(('127.0.0.1',4841))==0:raise RuntimeError('Preserve existing service on the local simulation port')
    out.mkdir(parents=True,exist_ok=False);runtime=out/'runtime';runtime.mkdir();source=Path('/opt/cps-modelica/build/native_water_tight_v1')
    sources={}
    for name,digest in ref['extra_source_sha256'].items():
        if sha(reference/name)!=digest:raise ValueError('Frozen native physical source changed')
        shutil.copyfile(reference/name,out/name);sources[name]=digest
    if sha(reference/'CPSProcess.mo')!=ref['source_sha256']:raise ValueError('Frozen primary source changed')
    shutil.copyfile(reference/'CPSProcess.mo',out/'CPSProcess.mo')
    members=[]
    for path in sorted(source.iterdir()):
        if not path.is_file() or not path.name.startswith(MODEL):continue
        if path.name!=MODEL and path.suffix not in ('.xml','.json','.bin'):continue
        target=runtime/path.name;shutil.copy2(path,target)
        digest=sha(path)
        if sha(target)!=digest:raise ValueError('Runtime copy differs')
        members.append({'path':path.name,'sha256':digest,'bytes':path.stat().st_size})
    exe=runtime/MODEL
    if not exe.is_file():raise ValueError('Exact retained executable missing')
    exe.chmod(exe.stat().st_mode|0o100)
    library=Path('/usr/lib/x86_64-linux-gnu/omc/libomopcua.so')
    command=[str(exe),'-embeddedServer=opc-ua','-embeddedServerPort=4841','-lv=LOG_STATS','-r='+str(out/'native_res.csv')]
    (out/'plan.json').write_text(json.dumps({'command':command,'runtime_members':members,'library_sha256':sha(library),
        'source_reference':str(reference),'wall_limit_s':a.wall_seconds,'allowed_writes':['OpenModelica.step','OpenModelica.run',
        'OpenModelica.realTimeScalingFactor','OpenModelica.enableStopTime','OpenModelica.terminate'],
        'full_source':a.full_source,'scheduled_event_phases':[1.,2.,10.] if a.scheduled_event_phases else [],
        'clock_policy':'Advance by native outputs; one same-time acknowledgement at each declared calibration event, no outcome oracle',
        'native_clock_sha256':sha(ROOT/'sim/processnet/native_clock.py'),'whole_testbed_qualified':False},indent=2)+'\n')
    (out/'executed_probe.py').write_bytes(Path(__file__).read_bytes())
    (out/'executed_native_clock.py').write_bytes((ROOT/'sim/processnet/native_clock.py').read_bytes())
    receipt=out.with_name(out.name+'_bounded_receipt.json');record={'status':'running','scope':'Native source transport probe only',
        'source_sha256':sources,'whole_testbed_qualified':False};result={'step_read_probe_completed':False,'physical_endpoints':None}
    started=time.monotonic()
    with (out/'native.log').open('x') as log:
        process=subprocess.Popen(command,cwd=runtime,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        group=os.getpgid(process.pid)
        if group!=process.pid or os.getsid(process.pid)!=process.pid:raise RuntimeError('Owned process group not established')
        record.update(pid=process.pid,process_group=group,command=command);receipt.write_text(json.dumps(record,indent=2)+'\n')
        try:
            result.update(asyncio.run(asyncio.wait_for(conversation(out,process,a.full_source,a.scheduled_event_phases),a.wall_seconds)))
            process.wait(timeout=10)
        except BaseException as exc:
            result.update(error=repr(exc),traceback=traceback.format_exc());traceback.print_exc()
        finally:
            if process.poll() is None:
                os.killpg(group,signal.SIGTERM)
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:os.killpg(group,signal.SIGKILL);process.wait(timeout=5)
    record.update(status='terminal',exit_code=process.returncode,wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    result.update(whole_testbed_qualified=False,process_exit_code=process.returncode,wall_s=record['wall_s'])
    artifact=out/'source_res.csv';completed=result.get('full_source_producer_completed') is True and process.returncode==0
    (out/'manifest.json').write_text(json.dumps({'passed':completed,'model':MODEL,'source_sha256':ref['source_sha256'],
        'extra_source_sha256':sources,'export_mode':'native-DASSL-OPCUA-step-source-control','artifact':artifact.name,
        'artifact_sha256':sha(artifact) if artifact.is_file() else None,'solver_tolerance':1e-10,
        'whole_testbed_qualified':False},indent=2)+'\n')
    (out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['step_read_probe_completed'] and process.returncode==0 else 1)


if __name__=='__main__':main()
