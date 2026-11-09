"""Launch the sub-phase R lockstep probe (development, not evidence): a Zenoh router on 127.0.0.1:7472 (ROS domain 72,
as in setup/run_robotcell.py), then the external motion client and setup/probe_ros2_lockstep.py in the Isaac Sim Pixi runtime, repeated to test
repeatability. One Isaac/ROS instance at a time: the port probe refuses to start beside another one.
"""
import argparse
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
    p.add_argument('--update-rate',type=int,default=120);p.add_argument('--runtime',type=Path,default=Path('C:/cps-envs/robot-platform'))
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
    with (out/'router.log').open('w') as log:
        router_process=subprocess.Popen(prefix+['ros2','run','rmw_zenoh_cpp','rmw_zenohd'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=flags)
        try:
            time.sleep(3)
            if router_process.poll() is not None:raise RuntimeError('Zenoh router failed')
            client_log=(out/'motion_client.log').open('w')
            client=subprocess.Popen(prefix+['python',str(ROOT/'sim/materialflow/robot_motion_client.py'),'--trace',str(out/'motion_client_trace.jsonl')],
                cwd=ROOT,env=env,stdout=client_log,stderr=subprocess.STDOUT,creationflags=flags)
            time.sleep(3)
            if client.poll() is not None:raise RuntimeError('Motion client failed')
            for k in range(1,a.repeats+1):
                with (out/f'probe_{k}.log').open('w') as plog:
                    probe_process=subprocess.Popen(prefix+['python',str(ROOT/'setup/probe_ros2_lockstep.py'),'--output',str(out/f'probe_{k}'),'--update-rate',str(a.update_rate)],
                        cwd=ROOT,env=env,stdout=plog,stderr=subprocess.STDOUT,creationflags=flags)
                    # A finished probe writes summary.json; Isaac can hang in teardown afterwards, so stop it from here.
                    deadline=time.monotonic()+1800
                    while probe_process.poll() is None and time.monotonic()<deadline and not (out/f'probe_{k}'/'summary.json').exists():time.sleep(2)
                    time.sleep(5);code=probe_process.poll();stop_tree(probe_process)
                print(f'probe {k} exit {code} summary {(out/f"probe_{k}"/"summary.json").exists()}',flush=True)
        finally:
            if 'client' in locals():stop_tree(client)
            stop_tree(router_process)


if __name__=='__main__':main()
