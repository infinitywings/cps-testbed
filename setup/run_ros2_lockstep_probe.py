"""Launch the sub-phase R lockstep probe (development, not evidence): a Zenoh router on 127.0.0.1:7472 (ROS domain 72,
as in setup/run_robotcell.py), then the external motion client and setup/probe_ros2_lockstep.py in the Isaac Sim Pixi runtime, repeated to test
repeatability. One Isaac/ROS instance at a time: the port probe refuses to start beside another one.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]


def stop_tree(process):
    """pixi.exe launches the real process as a child; end the whole tree this launcher started, nothing else."""
    if process.poll() is None:subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--repeats',type=int,default=2)
    p.add_argument('--update-rate',type=int,default=120);p.add_argument('--startup',choices=['playing','paused'],default='paused');p.add_argument('--loader',choices=['probe','spawner'],default='spawner')
    p.add_argument('--probe-timeout',type=int,default=600);p.add_argument('--enhanced-determinism',action='store_true');p.add_argument('--runtime',type=Path,default=Path('C:/cps-envs/robot-platform'))
    a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh output under outputs/ required')
    out.mkdir(parents=True);runtime=a.runtime.resolve();prefix=[str(runtime/'tools/pixi.exe'),'run','--manifest-path',str(runtime/'pixi.toml')]
    env=os.environ.copy();env.update(OMNI_KIT_ACCEPT_EULA='YES',PYTHONUNBUFFERED='1')
    configdir=runtime/'.pixi/envs/default/Library/share/rmw_zenoh_cpp/config'
    router=(configdir/'DEFAULT_RMW_ZENOH_ROUTER_CONFIG.json5').read_text();session=(configdir/'DEFAULT_RMW_ZENOH_SESSION_CONFIG.json5').read_text()
    assert 'tcp/[::]:7447' in router and 'tcp/localhost:7447' in session
    (out/'router.json5').write_text(router.replace('tcp/[::]:7447','tcp/127.0.0.1:7472'));(out/'session.json5').write_text(session.replace('tcp/localhost:7447','tcp/127.0.0.1:7472'))
    env.update(ZENOH_ROUTER_CONFIG_URI=str(out/'router.json5'),ZENOH_SESSION_CONFIG_URI=str(out/'session.json5'))
    probe=socket.socket()
    try:probe.bind(('127.0.0.1',7472))
    finally:probe.close()
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    # R1a: every start gets its own router and motion client, as a real run would. With one router for the whole series,
    # the previous probe's nodes (ended by os._exit) can linger in the router graph under the same names.
    try:
        for k in range(1,a.repeats+1):
            with (out/f'router_{k}.log').open('w') as log,(out/f'motion_client_{k}.log').open('w') as client_log,(out/f'probe_{k}.log').open('w') as plog:
                router_process=subprocess.Popen(prefix+['ros2','run','rmw_zenoh_cpp','rmw_zenohd'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=flags)
                client=probe_process=None
                try:
                    time.sleep(3)
                    if router_process.poll() is not None:raise RuntimeError('Zenoh router failed')
                    client=subprocess.Popen(prefix+['python',str(ROOT/'sim/materialflow/robot_motion_client.py'),'--trace',str(out/f'motion_client_trace_{k}.jsonl')],
                        cwd=ROOT,env=env,stdout=client_log,stderr=subprocess.STDOUT,creationflags=flags)
                    time.sleep(3)
                    if client.poll() is not None:raise RuntimeError('Motion client failed')
                    probe_process=subprocess.Popen(prefix+['python',str(ROOT/'setup/probe_ros2_lockstep.py'),'--output',str(out/f'probe_{k}'),'--update-rate',str(a.update_rate),'--startup',a.startup,'--loader',a.loader,*(['--enhanced-determinism'] if a.enhanced_determinism else [])],
                        cwd=ROOT,env=env,stdout=plog,stderr=subprocess.STDOUT,creationflags=flags)
                    # A finished probe writes summary.json; Isaac can hang in teardown afterwards, so stop it from here.
                    deadline=time.monotonic()+a.probe_timeout
                    while probe_process.poll() is None and time.monotonic()<deadline and not (out/f'probe_{k}'/'summary.json').exists():time.sleep(2)
                    # Give the probe time for its own ordered teardown before stopping whatever is left.
                    teardown_deadline=min(deadline,time.monotonic()+90)
                    while probe_process.poll() is None and (out/f'probe_{k}'/'summary.json').exists() and time.monotonic()<teardown_deadline:
                        if '"timeline_stopped"' in (out/f'probe_{k}'/'startup.json').read_text():break
                        time.sleep(2)
                    time.sleep(5);code=probe_process.poll()
                finally:
                    for proc in (probe_process,client,router_process):
                        if proc is not None:stop_tree(proc)
            print(f'probe {k} exit {code} summary {(out/f"probe_{k}"/"summary.json").exists()}',flush=True)
            time.sleep(10)  # let the router's port and any session leases expire before the next start
    finally:
            # Series summary: which starts completed, their lag/error and whether the target sequences are bitwise equal.
            runs=[]
            for k in range(1,a.repeats+1):
                f=out/f'probe_{k}'/'summary.json';st=out/f'probe_{k}'/'startup.json'
                r={'probe':k,'completed':f.exists(),'teardown_clean':st.exists() and json.loads(st.read_text())['stages'][-1]['stage']=='timeline_stopped','last_stage':json.loads(st.read_text())['stages'][-1]['stage'] if st.exists() else None}
                if f.exists():
                    d=json.loads(f.read_text());r.update(sha=d['target_sequence_sha256'],lag=[x.get('lag_frames') for x in d['analysis']],
                        max_abs_rad=max(x.get('max_abs_rad',1) for x in d['analysis']),accepted=all(g['accepted'] for g in d['goals']),
                        switch_steps=next((x.get('physics_steps_during_switch') for x in d['startup_stages'] if x['stage']=='activated'),None),
                        settled_max_abs_velocity=next((x.get('max_abs_joint_velocity') for x in d['startup_stages'] if x['stage']=='settled'),None))
                runs.append(r)
            done=[r for r in runs if r['completed']]
            (out/'series.json').write_text(json.dumps({'startup':a.startup,'loader':a.loader,'starts':len(runs),'completed':len(done),
                'distinct_target_sequences':len({r['sha'] for r in done}),'all_lag_zero':all(l==0 for r in done for l in r['lag']),
                'max_abs_rad':max((r['max_abs_rad'] for r in done),default=None),'runs':runs},indent=2))


if __name__=='__main__':main()
