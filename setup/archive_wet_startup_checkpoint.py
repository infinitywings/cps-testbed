"""Archive explicit terminal diagnostic or pinned-library evidence with byte hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--kind',choices=['cuts','line','buildings','cold','jacobian','transient','native','native-io','native-line'],required=True)
    p.add_argument('--case');p.add_argument('--include',type=Path,action='append',default=[])
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped output required')
    if a.kind in ['cuts','line','jacobian','transient','native','native-io','native-line']:
        base=ROOT/({'cuts':'outputs/wet_startup_cuts_20261028','line':'outputs/wet_line_diagnosis_20261029',
                    'jacobian':'outputs/wet_jacobian_diagnosis_20261029',
                    'transient':'outputs/wet_transient_diagnosis_20261029',
                    'native':'outputs/wet_native_opcua_20261029',
                    'native-io':'outputs/wet_native_io_20261029',
                    'native-line':'outputs/wet_native_line_20261029'}[a.kind])
        receipts=list(base.glob('*_bounded_receipt.json'))
        if not receipts or any(json.loads(r.read_text())['status'] not in ['terminal','wall_budget_exhausted'] for r in receipts):
            raise ValueError('Only terminal owned cuts may be archived')
        paths=list(base.rglob('*'))
        paths.extend((ROOT/'models/materialflow').glob('CPSWet*.mo'))
        paths.extend((ROOT/'models/materialflow/vendor').rglob('*'))
        paths.extend((ROOT/'configs/design').glob('wet*.json'))
        paths.extend(ROOT/name for name in ['setup/build_processnet.py','setup/run_wet_production_bounded.py',
            'setup/run_wet_solver_control.py','setup/audit_wet_startup_cut.py','setup/audit_wet_startup_inventory.py',
            'setup/preserve_wet_startup_runtime.py','setup/audit_wet_production_cold.py',
            'setup/prepare_buildings_library.py','setup/archive_wet_startup_checkpoint.py',
            'configs/modelica/buildings_14_0_0.json','docs/scenarios/WET_STARTUP_DIAGNOSIS_20261029_EN.md'])
        scope='46 terminal startup diagnostics, all original failures and five scoped passing cuts; excludes live whole-graph v15 and does not qualify the factory'
        if a.kind=='line':
            paths.extend(ROOT/name for name in ['setup/compare_wet_line_parameters.py','setup/compare_wet_source_coordinates.py',
                'setup/read_wet_initial_parameters.py','setup/read_wet_pump_states.py',
                'tests/test_wet_source_reference_guards.py','docs/scenarios/WET_COORDINATE_REPAIR_20261029_EN.md'])
            scope='Terminal idle-line partitions, numerical-coordinate controls, exact parameter readbacks and all original failures; excludes live full900s v16 and does not qualify the whole factory'
        if a.kind=='jacobian':
            paths.extend(ROOT/name for name in ['setup/analyze_wet_symbolic_pressure_block.py',
                'setup/check_wet_source_me.py','sim/materialflow/wet_source_owner.py',
                'setup/publish_wet_jacobian_evidence.py',
                'sim/processnet/cvode_diagnostics.py','sim/processnet/rhs_probe.py',
                'sim/processnet/model_exchange.py','sim/processnet/fmi.py','sim/processnet/state_domains.py',
                'sim/materialflow/finite_feed_step_budget.py','sim/materialflow/finite_feed.py',
                'setup/compare_wet_source_coordinates.py','tests/test_wet_export_failure_guards.py',
                'docs/scenarios/WET_JACOBIAN_AND_FMI_DIAGNOSIS_20261029_EN.md'])
            paths.append(ROOT/'outputs/wet_jacobian_checkpoint_20261029/mission_before_checkpoint_v1.json')
            scope='Twelve terminal compiler/export/FMI/initial-point diagnostic producers; all original failures and frozen FMU/solver readers. No completed new physical20s run or whole-factory qualification.'
        if a.kind=='transient':
            paths.extend(ROOT/name for name in ['setup/check_wet_source_me.py','setup/audit_wet_transient_errors.py',
                'setup/audit_wet_source_prefix.py','sim/materialflow/wet_transient_probe.py',
                'setup/inspect_wet_fmi_interface.py','setup/check_wet_numeric_contracts.py',
                'setup/inspect_wet_master_contract.py',
                'sim/materialflow/wet_source_owner.py','sim/processnet/model_exchange.py',
                'sim/processnet/cvode_diagnostics.py','sim/processnet/state_nominals.py',
                'sim/processnet/state_domains.py','sim/processnet/fmi.py',
                'tests/test_cvode_error_summary.py','tests/test_fmi_state_nominals.py',
                'tests/test_wet_export_failure_guards.py','setup/publish_wet_transient_evidence.py',
                'docs/scenarios/WET_TRANSIENT_ERROR_DIAGNOSIS_20261029_EN.md',
                'outputs/wet_jacobian_diagnosis_20261029/water_me_export_v1/ProcessNet.fmu',
                'outputs/wet_jacobian_diagnosis_20261029/water_me_export_v1/manifest.json',
                'outputs/wet_jacobian_diagnosis_20261029/water_me_bdf2_v1/source_res.csv',
                'outputs/wet_line_diagnosis_20261029/source_water_pt_v1/CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated_res.csv',
                'outputs/wet_line_diagnosis_20261029/source_water_pt_v1/manifest.json',
                'outputs/wet_transient_checkpoint_20261029/mission_before_checkpoint_v1.json'])
            scope='Terminal source-transient diagnostics, unsuccessful FMI source controls and tighter native reference control. Short diagnostic completion is not a full physical/FMI/factory admission; all failures/nulls retained.'
        if a.kind=='native':
            other=ROOT/'outputs/wet_internal_steps_20261029'
            if any(json.loads(p.read_text())['status'] not in ('terminal','wall_budget_exhausted') for p in other.glob('*_bounded_receipt.json')):
                raise ValueError('Supporting internal-step producer still live')
            paths.extend(other.rglob('*'))
            paths.extend(ROOT/name for name in ['setup/check_wet_source_me.py','setup/check_wet_numeric_contracts.py',
                'setup/probe_native_opcua.py','setup/prepare_native_opcua_client.py','setup/audit_native_opcua_source.py',
                'setup/audit_internal_step_protocol.py','setup/analyze_radau_trial_failure.py','setup/audit_wet_source_prefix.py',
                'setup/publish_wet_native_evidence.py','sim/processnet/model_exchange.py','sim/processnet/internal_steps.py',
                'sim/processnet/radau_driver.py','sim/processnet/bounded_jacobian.py','sim/processnet/native_clock.py',
                'sim/processnet/state_domains.py','sim/processnet/state_nominals.py','sim/processnet/fmi.py',
                'sim/materialflow/wet_source_owner.py','tests/test_fmi_internal_steps.py','tests/test_fmi_radau_driver.py',
                'tests/test_bounded_jacobian.py','tests/test_native_step_clock.py','configs/modelica/native_opcua_client.lock',
                'docs/scenarios/WET_NATIVE_TRANSPORT_20261029_EN.md',
                'outputs/wet_native_checkpoint_20261029/mission_before_checkpoint_v1.json',
                'outputs/wet_jacobian_diagnosis_20261029/water_me_export_v1/ProcessNet.fmu',
                'outputs/wet_line_diagnosis_20261029/source_water_pt_v1/CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated_res.csv',
                'outputs/wet_line_diagnosis_20261029/source_water_pt_v1/manifest.json'])
            scope='Five unsuccessful internal-CVODE/Radau controls, all trial/failure/censoring records, native five-step probe and two full-source attempts. Only the declared-program native20s source transport is admitted; no factory/actuation/PLC-ROS2 qualification.'
        if a.kind=='native-io':
            if len(receipts)!=10:raise ValueError('Expected ten closed bounded input/build/reference producers')
            paths.extend((ROOT/'sim/processnet').glob('*.py'))
            paths.extend((ROOT/'sim/materialflow').glob('*.py'))
            paths.extend((ROOT/'tests').glob('test_*.py'))
            paths.extend(ROOT/name for name in ['models/materialflow/CPSNativeIO.mo',
                'sim/processnet/native_input_bridge.c','setup/build_native_io_bounded.py',
                'setup/build_native_input_bridge.py','setup/probe_native_input_contract.py',
                'setup/run_native_input_source.py','setup/audit_native_input_source.py',
                'setup/audit_native_input_identity.py','setup/read_wet_initial_parameters.py',
                'setup/capture_native_io_dependencies.py',
                'setup/compare_wet_line_parameters.py','setup/check_wet_numeric_contracts.py',
                'setup/publish_native_input_evidence.py','docs/scenarios/WET_NATIVE_INPUTS_20261029_EN.md',
                'outputs/wet_native_io_checkpoint_20261029/mission_before_checkpoint_v1.json',
                'outputs/wet_native_io_checkpoint_20261029/mission_before_registration_v1.json',
                'outputs/wet_transient_diagnosis_20261029/native_water_tight_v1/CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated_res.csv',
                'outputs/wet_transient_diagnosis_20261029/native_water_tight_v1/manifest.json',
                'outputs/wet_line_diagnosis_20261029/source_stock_pt_v1/CPSWetDiagnostics.SourceStockBuildingsPTEquilibrated_res.csv',
                'outputs/wet_line_diagnosis_20261029/source_stock_pt_v1/manifest.json'])
            paths.append(ROOT/'outputs/wet_native_opcua_20261029/dependencies/omc_opc_ua_1_27_1.c')
            scope='Ten closed bounded source input/build/reference producers, three closed adapter compilations, all original failures and exact runtimes. Only water/stock20s native typed-input source profiles admitted; no whole-factory/PLC-ROS2/restart/attack qualification.'
        if a.kind=='native-line':
            if len(receipts)!=21:raise ValueError('Expected21closed bounded native line producers')
            paths.extend((ROOT/'outputs/native_compute_dependencies_20261029').rglob('*'))
            paths.extend((ROOT/'sim/processnet').glob('*.py'))
            paths.extend((ROOT/'sim/materialflow').glob('*.py'))
            paths.extend((ROOT/'tests').glob('test_*.py'))
            paths.extend((ROOT/'setup').glob('*native*.py'))
            paths.extend(ROOT/name for name in ['models/materialflow/CPSNativeLine.mo','models/materialflow/CPSNativeIO.mo',
                'sim/processnet/native_input_bridge.c','setup/download_private_openblas.py','setup/prepare_private_openblas.py',
                'setup/profile_wet_retained_runtime.py','setup/check_wet_numeric_contracts.py',
                'setup/read_wet_initial_parameters.py','setup/read_wet_pump_states.py','setup/read_wet_runtime_progress.py',
                'setup/compare_wet_line_parameters.py','setup/compare_wet_source_coordinates.py',
                'docs/scenarios/WET_NATIVE_LINE_CONTROL_20261029_EN.md',
                'outputs/wet_native_line_checkpoint_20261029/mission_before_checkpoint_v1.json',
                'outputs/wet_native_line_checkpoint_20261029/mission_before_registration_v1.json',
                'outputs/wet_line_diagnosis_20261029/idle_line_pt_v1/manifest.json',
                'outputs/wet_line_diagnosis_20261029/idle_line_pt_v1/CPSWetDiagnostics.LineBuildingsPTIdle_res.csv',
                'outputs/wet_line_diagnosis_20261029/idle_line_pt_v1/retained_runtime/CPSWetDiagnostics.LineBuildingsPTIdle_init.xml',
                'outputs/wet_transient_diagnosis_20261029/native_water_tight_v1/manifest.json',
                'outputs/wet_transient_diagnosis_20261029/native_water_tight_v1/CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated_res.csv',
                'outputs/wet_native_opcua_20261029/dependencies/omc_opc_ua_1_27_1.c'])
            scope='21closed bounded native source/line build/control/reference producers, passive actual RHS/namespace diagnostics and all original failures. Legacy idle refactor/source-scoped checks pass; complete active line/factory remains unqualified. Includes exact binary variants, private dependency package/runtime and native accepted-prefix data.'
    elif a.kind=='buildings':
        base=ROOT/'outputs/modelica_buildings_20261028';paths=list(base.rglob('*'))
        paths.extend([ROOT/'configs/modelica/buildings_14_0_0.json',ROOT/'setup/prepare_buildings_library.py',
            ROOT/'outputs/modelica_dependencies/buildings_14_0_0/install_verified.json',
            ROOT/'docs/scenarios/WET_STARTUP_DIAGNOSIS_20261029_EN.md'])
        scope='Pinned official Buildings14.0.0 archive/source digests and full Wetter2013 paper, all8page readings/renders; recognized component basis, not whole-factory proof'
    else:
        if not a.case or Path(a.case).name!=a.case or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_' for c in a.case):
            raise ValueError('Explicit simple closed cold case required')
        parent=ROOT/'outputs/wet_production_20261028';base=parent/a.case
        receipt=parent/(a.case+'_bounded_receipt.json');owner=json.loads(receipt.read_text())
        if owner['status'] not in ['terminal','wall_budget_exhausted']:raise ValueError('Cold producer still live')
        if not (base/'terminal_runtime_preservation.json').is_file():raise ValueError('Preserve exact closed native runtime first')
        paths=list(base.rglob('*'))+[receipt]
        paths.extend(parent.glob(a.case+'_executed_*.py'));paths.extend(parent.glob(a.case+'_bounded.log'))
        for folder in a.include:
            folder=folder.resolve()
            if not folder.is_relative_to(ROOT/'outputs') or not folder.is_dir():raise ValueError('Explicit scoped supporting output required')
            for claim in [folder/'receipt.json',folder.with_name(folder.name+'_bounded_receipt.json')]:
                if claim.is_file() and json.loads(claim.read_text()).get('status')=='running':raise ValueError('Supporting producer still live')
                if claim.is_file():paths.append(claim)
            paths.extend(folder.parent.glob(folder.name+'_executed_*.py'))
            paths.extend(folder.parent.glob(folder.name+'_bounded.log'))
            paths.extend(folder.rglob('*'))
        paths.extend(ROOT/name for name in ['setup/audit_wet_production_cold.py','setup/profile_wet_retained_runtime.py',
            'setup/inspect_wet_cold_prefix.py','setup/run_wet_solver_control.py','setup/preserve_wet_startup_runtime.py',
            'setup/read_wet_pump_states.py','setup/audit_wet_jacobian_structure.py',
            'tests/test_wet_production_failure_audit.py','configs/design/wet_production_cold_admission_v3.json',
            'configs/design/wet_production_cold_admission_v4.json'])
        scope='Closed900s cold candidate '+a.case+' and explicitly included audits/profiles/partial observations; all original outcomes preserved, no whole-factory qualification'
    paths=sorted(set(f.resolve() for f in paths if f.is_file() and f.suffix!='.pyc'))
    if any(not f.is_relative_to(ROOT) or f.is_symlink() or f.name.startswith('.env') for f in paths):raise ValueError('Unsafe evidence member')
    out.mkdir(parents=True,exist_ok=False);archive=out/(a.kind+'_checkpoint.zip');members=[]
    with zipfile.ZipFile(archive,'x') as z:
        for path in paths:
            digest=sha(path);name=path.relative_to(ROOT).as_posix()
            z.write(path,name,compress_type=zipfile.ZIP_STORED if path.suffix in ['.gz','.zip','.png'] else zipfile.ZIP_DEFLATED)
            if sha(path)!=digest:raise ValueError('Evidence changed: '+name)
            members.append({'path':name,'sha256':digest,'bytes':path.stat().st_size})
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError('ZIP CRC failure')
        for item in members:
            with z.open(item['path']) as incoming:
                if hashlib.file_digest(incoming,'sha256').hexdigest()!=item['sha256']:raise ValueError('ZIP member changed')
    manifest={'archive':archive.name,'bytes':archive.stat().st_size,'sha256':sha(archive),
        'members':members,'members_verified':True,'scope':scope}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k!='members'}),flush=True)


if __name__=='__main__':main()
