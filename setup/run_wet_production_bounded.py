"""Run one fresh cold-graph build in an owned process group with a wall budget.

Use the isolated Linux runtime. A timeout is censored implementation evidence,
never a physical outcome. Do not retry into an existing experiment folder.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--wall-seconds', type=float, default=600)
    p.add_argument('--conservative-pump', action='store_true')
    p.add_argument('--buildings-pump', action='store_true')
    p.add_argument('--pt-buildings-pump', action='store_true')
    p.add_argument('--dae-mode',action='store_true')
    p.add_argument('--symbolic-jacobian',action='store_true')
    p.add_argument('--symbolic-debug',action='store_true')
    p.add_argument('--symbolic-no-tearing',action='store_true')
    p.add_argument('--new-backend',action='store_true')
    p.add_argument('--force-scalarize',action='store_true')
    p.add_argument('--export-me',action='store_true')
    p.add_argument('--diagnostic-tolerance',type=float,choices=[1e-9,1e-10],default=1e-9)
    p.add_argument('--diagnostic',choices=['InventoryRest','SourceWater','SourceStock','MixRest','TransferRest','MixSuction','SourceWaterSuction','SourceStockSuction','MixPortMomentum','SourceWaterPortMomentum','SourceStockPortMomentum','SourceWaterTopology','SourceStockTopology','SourceWaterReturnMomentum','SourceStockReturnMomentum','SourceWaterNativeStates','SourceStockNativeStates','SourceWaterLibraryStates','SourceStockLibraryStates','SourceWaterSuctionStates','SourceStockSuctionStates','SourceWaterBuildings','SourceStockBuildings','SourceWaterBuildingsSuction','SourceStockBuildingsSuction','SourceWaterBuildingsOpenBypass','SourceWaterBuildingsFreeDischarge','SourceWaterBuildingsPortRe','SourceStockBuildingsPortRe','SourceWaterBuildingsEquilibrated','SourceStockBuildingsEquilibrated','LineBuildingsIdle','LoopBuildingsIdle','TransferBuildingsIdle','LoopBuildingsPTIdle','LineBuildingsPTIdle','SourceWaterBuildingsPTEquilibrated','SourceStockBuildingsPTEquilibrated'])
    a = p.parse_args()
    if a.diagnostic_tolerance!=1e-9 and (a.diagnostic!='SourceWaterBuildingsPTEquilibrated' or
            a.export_me or a.symbolic_jacobian or a.dae_mode):
        p.error('The tighter reference is scoped to the unchanged native water PT diagnostic')
    if sum([a.conservative_pump,a.buildings_pump,a.pt_buildings_pump,bool(a.diagnostic)])>1:
        p.error('Select one explicit candidate or diagnostic, never ambiguous physics')
    if a.dae_mode and a.symbolic_jacobian:
        p.error('The initial symbolic profile is explicitly ODE-only; do not combine unqualified modes')
    if a.symbolic_debug and not a.symbolic_jacobian:
        p.error('Symbolic diagnostics require the explicit symbolic Jacobian profile')
    if a.symbolic_no_tearing and not a.symbolic_jacobian:
        p.error('The no-tearing control requires the explicit symbolic Jacobian profile')
    if a.new_backend and (not a.symbolic_jacobian or a.symbolic_debug or a.symbolic_no_tearing):
        p.error('The experimental backend control is a separate symbolic profile')
    if a.force_scalarize and not a.new_backend:
        p.error('The scalarization control is scoped to the experimental backend')
    if a.export_me and (a.symbolic_jacobian or a.dae_mode):
        p.error('The initial FMI control uses the existing numeric ODE export profile')
    out = a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or not 30<=a.wall_seconds<=1800:
        raise ValueError('Fresh project output and bounded 30..1800 second budget required')
    receipt = out.with_name(out.name+'_bounded_receipt.json')
    if receipt.exists():raise ValueError('Preserve prior ownership receipt')
    model = 'CPSWetProduction.ConservativeColdReference' if a.conservative_pump else 'CPSWetProduction.ColdReference'
    if a.diagnostic:model='CPSWetDiagnostics.'+a.diagnostic
    if a.buildings_pump:model='CPSWetBuildings.ColdReference'
    if a.pt_buildings_pump:model='CPSWetBuildings.PTColdReference'
    horizon=20 if a.diagnostic else 900
    cmd = [sys.executable,str(ROOT/'setup/build_processnet.py'),'--output',str(out),
           '--model',model,'--seconds',str(horizon),'--tolerance',str(a.diagnostic_tolerance)]
    cmd += ['--fmu-type','me'] if a.export_me else ['--simulate']
    if a.dae_mode:cmd += ['--compiler-options=--daeMode','--solver','ida','--simulation-flags=-daeMode -nls=kinsol -lv=LOG_STATS']
    if a.symbolic_jacobian:
        options='--generateDynamicJacobian=symbolic'
        if a.new_backend:options+=' --newBackend'
        if a.force_scalarize:options+=' -d=forceScalarize'
        if a.symbolic_no_tearing:options+=' --tearingMethod=noTearing'
        if a.symbolic_debug:options+=' -d=symjacdump,debugAlgebraicLoopsJacobian,failtrace,tearingdump'
        cmd += ['--compiler-options='+options,
                '--simulation-flags=-jacobian=coloredSymbolical -lv=LOG_STATS']
    sources = ['models/materialflow/CPSWetMaterial.mo','models/materialflow/vendor/CPSTraceVessels.mo',
               'models/materialflow/vendor/CPSTraceMachines.mo','models/materialflow/CPSWetProduction.mo']
    if a.conservative_pump or a.buildings_pump or a.pt_buildings_pump or a.diagnostic:sources.insert(-1,'models/materialflow/CPSWetPump.mo')
    if a.diagnostic:sources.append('models/materialflow/CPSWetDiagnostics.mo')
    if a.buildings_pump or a.pt_buildings_pump or (a.diagnostic and 'Buildings' in a.diagnostic):
        metadata=json.loads((ROOT/'outputs/modelica_dependencies/buildings_14_0_0/install_verified.json').read_text())
        package=Path(metadata['package_path'])
        if hashlib.sha256(package.read_bytes()).hexdigest()!=metadata['package_sha256']:raise ValueError('Installed Buildings package changed')
        for entry in metadata['verified_source_files']:
            if hashlib.sha256((package.parent/entry['path']).read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('Installed Buildings source changed')
        cmd += ['--extra-library',str(package)]
        if a.diagnostic:sources.insert(-1,'models/materialflow/CPSWetBuildings.mo')
        else:sources.append('models/materialflow/CPSWetBuildings.mo')
    hashes = {}
    for name in sources:
        data = (ROOT/name).read_bytes();hashes[name] = hashlib.sha256(data).hexdigest()
        cmd += ['--extra-source',str(ROOT/name)]
    out.parent.mkdir(parents=True,exist_ok=True)
    wrapper_bytes = Path(__file__).read_bytes()
    out.with_name(out.name+'_executed_wrapper.py').write_bytes(wrapper_bytes)
    out.with_name(out.name+'_executed_builder.py').write_bytes((ROOT/'setup/build_processnet.py').read_bytes())
    log = out.with_name(out.name+'_bounded.log')
    started = time.monotonic()
    with log.open('x') as stream:
        proc = subprocess.Popen(cmd,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        pid, group = proc.pid, os.getpgid(proc.pid)
        if group!=pid or os.getsid(pid)!=pid:
            proc.terminate();raise RuntimeError('Owned process group could not be isolated')
        record = {'command':cmd,'pid':pid,'process_group':group,'wall_limit_s':a.wall_seconds,
                  'solver_tolerance':a.diagnostic_tolerance,
                  'numerical_mode':'fully_implicit_dae' if a.dae_mode else
                    ('experimental_backend_symbolic' if a.new_backend else
                     ('reduced_ode_symbolic_jacobian' if a.symbolic_jacobian else 'default_reduced_ode')),
                  'scope':'fmi_export_only' if a.export_me else
                    ('diagnostic_cut_only' if a.diagnostic else 'full_cold_commissioning_candidate'),
                  'source_sha256':hashes,'status':'running','whole_testbed_qualified':False,
                  'executed_wrapper_sha256':hashlib.sha256(wrapper_bytes).hexdigest()}
        receipt.write_text(json.dumps(record,indent=2)+'\n')
        timed_out = False
        try:code = proc.wait(timeout=a.wall_seconds)
        except subprocess.TimeoutExpired:
            # This is the process group created and verified above, never a WSL-wide stop.
            timed_out = True;os.killpg(group,signal.SIGTERM)
            try:code = proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(group,signal.SIGKILL);code = proc.wait(timeout=10)
    record.update(status='wall_budget_exhausted' if timed_out else 'terminal',exit_code=code,
                  wall_s=time.monotonic()-started,physical_outcome='not_evaluated_export_only' if a.export_me
                    else 'inconclusive_pending_independent_audit')
    record['frozen_build_sources_match_receipt'] = all((out/Path(name).name).is_file()
        and hashlib.sha256((out/Path(name).name).read_bytes()).hexdigest()==h for name,h in hashes.items())
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2))
    return 124 if timed_out else code


if __name__=='__main__':raise SystemExit(main())
