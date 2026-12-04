"""Build a fresh input-contract fixture in an owned, externally bounded group."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]


def main():
    names={'water-input':'CPSNativeIO.WaterInput','water-reference':'CPSNativeIO.WaterReference',
        'stock-input':'CPSNativeIO.StockInput','stock-reference':'CPSNativeIO.StockReference',
        'line-input':'CPSNativeLine.FeedLineInput','line-reference':'CPSNativeLine.FeedLineReference',
        'dual-line-input':'CPSNativeLine.DualFeedLineInput','legacy-line-reference':'CPSWetDiagnostics.LineBuildingsPTIdle',
        'preopen-line-input':'CPSNativeLine.PreopenFeedLineInput','preopen-line-reference':'CPSNativeLine.PreopenFeedLineReference',
        'preopen-source-reference':'CPSNativeLine.PreopenSourceReference',
        'smoothcheck-line-input':'CPSWetSmoothCheck.FeedLineInput','smoothcheck-line-reference':'CPSWetSmoothCheck.FeedLineReference',
        'smoothcheck-dual-line-input':'CPSWetSmoothCheckDual.FeedLineInput','smoothcheck-dual-line-reference':'CPSWetSmoothCheckDual.FeedLineReference',
        'transfer-line-input':'CPSWetSmoothCheck.FeedLineInput','transfer-line-reference':'CPSWetTransferGate.ColdTransferReference',
        'trip-line-input':'CPSWetSmoothCheck.FeedLineInput','trip-line-reference':'CPSWetTransferGate.CloseTripReference',
        'asym-dual-line-input':'CPSWetSmoothCheckDual.FeedLineInput','asym-dual-line-reference':'CPSWetTransferGate.DualAsymReference',
        'thermal-line-input':'CPSWetThermal.HeatGateInput','thermal-line-reference':'CPSWetThermal.HeatGateReference',
        'recipe-line-input':'CPSWetThermal.ThermalLineInput','recipe-dual-input':'CPSWetThermal.DualThermalLineInput','replay-reference':None,
        'production-line-input':'CPSWetThermal.ProductionLineInput','production-dual-input':'CPSWetThermal.DualProductionLineInput',
        'filling-line-input':'CPSWetThermal.FillingLineInput','filling-dual-input':'CPSWetThermal.DualFillingLineInput',
        'filling-sl-line-input':'CPSWetThermal.FillingLineInputSL','filling-sl2-line-input':'CPSWetThermal.FillingLineInputSL2',
        'filling-slc-line-input':'CPSWetThermalSLM.FillingLineInputSLC','filling-sld-line-input':'CPSWetThermalSLM.FillingLineInputSLD',
        'filling-sls-line-input':'CPSWetThermalSLM.FillingLineInputSLS','filling-slt-line-input':'CPSWetThermalSLM.FillingLineInputSLT',
        'filling-slt-dual-input':'CPSWetThermalSLMDual.DualFillingLineInputSLT',
        'filling-slt-hfix-line-input':'CPSWetHFix.FillingLineInputSLT','filling-slt-hfix-dual-input':'CPSWetHFix.DualFillingLineInputSLT',
        **{f'smoothcheck-{v.lower()}-line-{k}':f'CPSWetSmoothCheckSensitivity.{v}.FeedLine{m}'
            for v in ['LeakLow','LeakHigh','CloseLow','CloseHigh'] for k,m in [('input','Input'),('reference','Reference')]}}
    p=argparse.ArgumentParser();p.add_argument('--profile',choices=list(names),required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--wall-seconds',type=int,default=180)
    p.add_argument('--tolerance',type=float,choices=[1e-9,1e-10],default=1e-10)
    # Closed-loop runs: their horizon is declared per run, and the reference is a generated replay of their transactions.
    p.add_argument('--seconds',type=int,help='recipe-*/replay-reference horizon');p.add_argument('--replay-source',type=Path)
    p.add_argument('--replay-model');p.add_argument('--replay-lines',type=int,choices=[1,2],default=1)
    p.add_argument('--replay-cip',action='store_true',help='replayed plant is a ProductionLineInput')
    p.add_argument('--replay-filling',action='store_true',help='replayed plant is a FillingLineInput')
    p.add_argument('--diagnostic-filter',help='diagnostic only: extra result-file regex on top of the I/O contract channels')
    p.add_argument('--simulation-flags',default='',help='diagnostic only: OpenModelica runtime flags for a --simulate reference')
    # Goal 2 M1 W3a (decision D5, docs/scenarios/S1_W3A_RUNNER_CAMPAIGN_20261204_EN.md): the S1 campaign needs the dual H-fix
    # plant beyond 7,200 s. Declared for that one profile only; the build is otherwise identical (same sources, model,
    # tolerance, filter and 0.1 s communication interval), so only its stop time differs.
    p.add_argument('--campaign-horizon',action='store_true',help='S1 campaign: filling-slt-hfix-dual-input horizon up to 18,000 s');a=p.parse_args()
    if (a.diagnostic_filter or a.simulation_flags) and a.profile!='replay-reference':raise ValueError('Diagnostic output options are for replay references only')
    # The cold-transfer (40 s), close-trip (80 s) and asymmetric dual (100 s) gates need longer horizons and wall budgets;
    # all other profiles keep 20 s / 300 s.
    horizons={'transfer-':40,'trip-':80,'asym-':100,'thermal-':700,'recipe-':a.seconds,'replay-':a.seconds,'production-':a.seconds,'filling-':a.seconds}
    if a.campaign_horizon and a.profile!='filling-slt-hfix-dual-input':raise ValueError('The campaign horizon is declared for the dual H-fix plant only')
    longest=18000 if a.campaign_horizon else 7200
    if a.profile.startswith(('recipe-','replay-','production-','filling-')) and not (a.seconds and 30<=a.seconds<=longest):raise ValueError('Declared recipe horizon required')
    if (a.profile=='replay-reference')!=bool(a.replay_source and a.replay_model):raise ValueError('Replay source and model go with replay-reference only')
    transfer=a.profile.startswith(tuple(horizons))
    seconds=next((v for k,v in horizons.items() if a.profile.startswith(k)),20)
    if a.tolerance!=1e-10 and a.profile not in ['legacy-line-reference','line-input','line-reference','preopen-line-input','preopen-line-reference'] and not a.profile.startswith(('smoothcheck-',*horizons)):
        raise ValueError('Baseline tolerance control requires a declared line profile')
    out=a.output.resolve();receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=(7200 if transfer else 300):raise ValueError('Fresh bounded output required')
    model=a.replay_model if a.profile=='replay-reference' else names[a.profile]
    installed=json.loads((ROOT/'outputs/modelica_dependencies/buildings_14_0_0/install_verified.json').read_text())
    package=Path(installed['package_path'])
    for entry in installed['verified_source_files']:
        if hashlib.sha256((package.parent/entry['path']).read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('Installed Buildings source changed')
    sources=['models/materialflow/CPSWetMaterial.mo','models/materialflow/vendor/CPSTraceVessels.mo',
        'models/materialflow/vendor/CPSTraceMachines.mo','models/materialflow/CPSWetPump.mo',
        'models/materialflow/CPSWetProduction.mo','models/materialflow/CPSWetBuildings.mo','models/materialflow/CPSNativeIO.mo']
    if 'line-' in a.profile or a.profile.startswith(('recipe-','replay-','production-','filling-')) or model.startswith('CPSNativeLine.'):
        sources+=['models/materialflow/CPSWetDiagnostics.mo','models/materialflow/CPSNativeLine.mo']
    if model.startswith(('CPSWetSmoothCheck','CPSWetTransferGate.','CPSWetThermal')) or a.profile=='replay-reference':
        sources+=['models/materialflow/CPSWetSmoothCheck.mo']
    if model.startswith('CPSWetSmoothCheckSensitivity.'):
        sources+=['models/materialflow/CPSWetSmoothCheckSensitivity.mo']
    if model.startswith('CPSWetSmoothCheckDual.'):
        sources+=['models/materialflow/CPSWetSmoothCheckDual.mo']
    if model.startswith('CPSWetThermal') or a.profile=='replay-reference':
        sources+=['models/materialflow/CPSWetThermal.mo']
    if model.startswith(('CPSWetThermalSLM.','CPSWetThermalSLMDual.')) or (a.profile=='replay-reference' and 'CPSWetThermalSLM' in a.replay_source.read_text()):
        sources+=['models/materialflow/CPSWetSmoothFriction.mo','models/materialflow/CPSWetThermalSLM.mo']
    if model.startswith('CPSWetThermalSLMDual.') or (a.profile=='replay-reference' and 'CPSWetThermalSLMDual.' in a.replay_source.read_text()):
        sources+=['models/materialflow/CPSWetThermalSLMDual.mo']
    if model.startswith('CPSWetHFix.') or (a.profile=='replay-reference' and 'CPSWetHFix.' in a.replay_source.read_text()):
        # Plan H-fix (docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md): SLM-2b with both opt-in H-fixes.
        for name in ['CPSWetSmoothCheck.mo','CPSWetThermal.mo','CPSWetSmoothFriction.mo','CPSWetThermalSLM.mo','CPSWetHFix.mo']:
            if 'models/materialflow/'+name not in sources:sources+=['models/materialflow/'+name]
    if a.profile=='replay-reference':sources+=[str(a.replay_source.resolve().relative_to(ROOT))]
    if model.startswith('CPSWetTransferGate.'):
        sources+=['models/materialflow/CPSWetTransferGate.mo']+(['models/materialflow/CPSWetSmoothCheckDual.mo'] if 'Dual' in model else [])
    command=[sys.executable,str(ROOT/'setup/build_processnet.py'),'--output',str(out),'--model',model,
        '--seconds',str(seconds),'--tolerance',str(a.tolerance),'--extra-library',str(package)]
    command+=['--simulate'] if a.profile.endswith('reference') else ['--build-native']
    if a.profile.startswith(('recipe-','replay-','production-','filling-')):
        # Long closed-loop horizons: keep only the I/O contract's channels in the result files (exact-name regex).
        import re
        from sim.materialflow.line_channels import thermal_line_spec
        spec,_=thermal_line_spec(2 if 'dual' in a.profile or a.replay_lines==2 else 1,cip=a.profile.startswith(('production-','filling-')) or a.replay_cip or a.replay_filling,
            filling=a.profile.startswith('filling-') or a.replay_filling)
        keep=sorted(set(spec['read_channels'])|{v['node'] for v in spec['payload'].values()}|{spec['epoch'],spec['commit']})
        prefix=r'plant\.' if a.profile=='replay-reference' else ''
        command+=['--variable-filter','time|'+'|'.join(prefix+re.escape(n) for n in keep if n!='time')+('|'+a.diagnostic_filter if a.diagnostic_filter else '')]
    if a.simulation_flags:command+=['--simulation-flags='+a.simulation_flags]
    hashes={}
    for name in sources:
        hashes[name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest();command+=['--extra-source',str(ROOT/name)]
    out.parent.mkdir(parents=True,exist_ok=True)
    out.with_name(out.name+'_executed_wrapper.py').write_bytes(Path(__file__).read_bytes())
    out.with_name(out.name+'_executed_builder.py').write_bytes((ROOT/'setup/build_processnet.py').read_bytes())
    started=time.monotonic()
    with out.with_name(out.name+'_bounded.log').open('x') as log:
        process=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        group=os.getpgid(process.pid)
        if group!=process.pid or os.getsid(process.pid)!=process.pid:process.terminate();raise RuntimeError('Owned compiler group not established')
        record={'status':'running','command':command,'pid':process.pid,'process_group':group,'source_sha256':hashes,
            'model':model,'horizon_s':seconds,'wall_limit_s':a.wall_seconds,'scope':'native input fixture build/reference only','whole_testbed_qualified':False}
        receipt.write_text(json.dumps(record,indent=2)+'\n');expired=False
        try:code=process.wait(timeout=a.wall_seconds)
        except subprocess.TimeoutExpired:
            expired=True;os.killpg(group,signal.SIGTERM)
            try:code=process.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(group,signal.SIGKILL);code=process.wait(timeout=5)
    record.update(status='wall_budget_exhausted' if expired else 'terminal',exit_code=code,wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2));raise SystemExit(124 if expired else code)


if __name__=='__main__':main()
