"""Build a separate, hash-bound adapter; never replace installed libraries."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[1]
UPSTREAM=Path('/usr/lib/x86_64-linux-gnu/omc/libomopcua.so')
UPSTREAM_SHA='57cce820de590745dc5a524453826d0ea12c048fe7a271f86405a67d7e998c8a'


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped output required')
    version=subprocess.run(['omc','--version'],capture_output=True,text=True,check=True).stdout.strip()
    if version!='OpenModelica 1.27.1' or digest(UPSTREAM)!=UPSTREAM_SHA:raise ValueError('Unqualified native runtime')
    out.mkdir(parents=True,exist_ok=False);source=out/'native_input_bridge.c'
    source.write_bytes((ROOT/'sim/processnet/native_input_bridge.c').read_bytes())
    artifact=out/'libcps_native_input.so'
    command=['gcc','-shared','-fPIC','-Wall','-Wextra','-Werror','-O2','-DOM_HAVE_PTHREADS','-I/usr/include/omc/c',str(source),
        '-L/usr/lib/x86_64-linux-gnu/omc','-lSimulationRuntimeC','-ldl','-lpthread','-o',str(artifact)]
    result=subprocess.run(command,capture_output=True,text=True,timeout=30)
    (out/'build.log').write_text(result.stdout+result.stderr)
    dependencies={}
    if result.returncode==0:
        listing=subprocess.run(['gcc','-M','-DOM_HAVE_PTHREADS','-I/usr/include/omc/c',str(source)],
            capture_output=True,text=True,check=True,timeout=10).stdout
        for name in shlex.split(listing.replace('\\\n',' ').split(':',1)[1]):
            path=Path(name)
            if path!=source:dependencies[str(path.resolve())]=digest(path)
        dependencies['/usr/lib/x86_64-linux-gnu/omc/libSimulationRuntimeC.so']=digest(Path('/usr/lib/x86_64-linux-gnu/omc/libSimulationRuntimeC.so'))
    record={'passed':result.returncode==0,'version':version,'command':command,'exit_code':result.returncode,
        'upstream_path':str(UPSTREAM),'upstream_sha256':digest(UPSTREAM),'source_sha256':digest(source),
        'artifact':artifact.name,'artifact_sha256':digest(artifact) if artifact.exists() else None,
        'compiler':subprocess.run(['gcc','--version'],capture_output=True,text=True,check=True).stdout.splitlines()[0],
        'abi_dependencies':dependencies,
        'namespace_ready_marker':'CPS_INPUT_BRIDGE_NAMESPACE_READY',
        'passive_rhs_probe_supported':True,
        'passive_jacobian_probe_supported':True,
        'timed_jacobian_probe_supported':True,
        'jacobian_nominal_floor_supported':True,
        'jacobian_nominal_floor_upstream':'OpenModelica6e59e6f0833db173c2f55717ce9ebbb568ee3618 numericalJacobianStep, factor1',
        'passive_rhs_probe_scope':'First1000 existing callbacks, including native solver trial points; never a physical trajectory',
        'passive_branch_counter_supported':True,
        'passive_branch_counter_scope':'Per-window callback/context/burst counts and signal sign changes only; no state vectors, evaluations or writes',
        'scope':'Single native model/server; input-event application only; safe solver boot required',
        'whole_testbed_qualified':False}
    (out/'manifest.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
    raise SystemExit(result.returncode)


if __name__=='__main__':main()
