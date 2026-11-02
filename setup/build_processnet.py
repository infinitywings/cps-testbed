"""Compile/export frozen source inside the isolated Linux compiler runtime."""
import argparse,hashlib,json,shutil,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--model',default='CPSProcess.CircuitNetwork');p.add_argument('--simulate',action='store_true');p.add_argument('--seconds',type=float,default=160);p.add_argument('--tolerance',type=float,default=1e-8);p.add_argument('--compiler-options',default='');p.add_argument('--library-path',type=Path,default=Path('/opt/cps-modelica/libraries'));p.add_argument('--fmu-type',choices=['cs','me'],default='cs')
    p.add_argument('--extra-source',type=Path,action='append',default=[],help='Additional versioned Modelica models; copied and hash-bound in the build')
    p.add_argument('--extra-library',type=Path,action='append',default=[],help='Installed library package.mo; loaded in place and hash-bound')
    p.add_argument('--solver',choices=['dassl','ida'],default='dassl')
    p.add_argument('--simulation-flags',default='')
    p.add_argument('--variable-filter',default='.*',help='Result-file variable regex (default: all variables)')
    p.add_argument('--build-native',action='store_true',help='Build a native executable without running a physical trajectory')
    a=p.parse_args()
    if a.build_native and a.simulate:p.error('Select build-only or simulation explicitly')
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    source=ROOT/'models/processnet/CPSProcess.mo';snapshot=out/'CPSProcess.mo';shutil.copyfile(source,snapshot)
    extra_sources={}
    for path in a.extra_source:
        path=path.resolve();target=out/path.name
        if path.suffix!='.mo' or target.exists():raise ValueError('Use distinct Modelica source filenames')
        shutil.copyfile(path,target)
        extra_sources[target.name]=hashlib.sha256(target.read_bytes()).hexdigest()
    work=Path('/opt/cps-modelica/build')/out.name;work.mkdir(exist_ok=False)
    packages={name:next(path for path in (a.library_path/name/'package.mo',a.library_path/(name+' 4.1.0')/'package.mo') if path.exists()) for name in ('Modelica','ModelicaServices')}
    prefix=[f'setModelicaPath({json.dumps(str(a.library_path))});',f'loadFile({json.dumps(str(a.library_path/"Complex.mo"))});']
    prefix += [f'loadFile({json.dumps(str(packages[name]))});' for name in ('ModelicaServices','Modelica')]
    prefix += ['getSourceFile(Modelica);','getSourceFile(ModelicaServices);',f'loadFile({json.dumps(str(snapshot))});','getErrorString();']
    libraries=[]
    for path in a.extra_library:
        path=path.resolve()
        if path.name!='package.mo' or not path.is_file():raise ValueError('Installed package.mo required')
        name=path.parent.name.split(' ')[0]
        if not name.isidentifier():raise ValueError('Library folder must start with its Modelica package name')
        prefix += [f'loadFile({json.dumps(str(path))});',f'getSourceFile({name});','getErrorString();']
        libraries.append({'name':name,'package_path':str(path),'package_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    for name in extra_sources:prefix += [f'loadFile({json.dumps(str(out/name))});','getErrorString();']
    if a.compiler_options:prefix.append(f'setCommandLineOptions({json.dumps(a.compiler_options)});')
    if a.simulate:
        operation=f'simulate({a.model},stopTime={a.seconds},numberOfIntervals={round(a.seconds*10)},tolerance={a.tolerance},method={json.dumps(a.solver)},simflags={json.dumps(a.simulation_flags)},outputFormat="csv",variableFilter={json.dumps(a.variable_filter)});'
        expected=work/(a.model+'_res.csv')
    elif a.build_native:
        operation=f'buildModel({a.model},startTime=0,stopTime={a.seconds},numberOfIntervals={round(a.seconds*10)},tolerance={a.tolerance},method={json.dumps(a.solver)},outputFormat="csv",variableFilter={json.dumps(a.variable_filter)});'
        expected=work/a.model
    else:
        if a.fmu_type=='cs':prefix.append('setCommandLineOptions("--fmiFlags=s:cvode");')
        operation=f'buildModelFMU({a.model},version="2.0",fmuType="{a.fmu_type}",fileNamePrefix="ProcessNet",platforms={{"static"}});'
        expected=work/'ProcessNet.fmu'
    script=out/'build.mos';script.write_text('\n'.join(prefix+[operation,'getErrorString();']))
    started=time.monotonic()
    with (out/'compiler.log').open('w') as stream:result=subprocess.run(['omc',str(script)],cwd=work,stdout=stream,stderr=subprocess.STDOUT)
    log=(out/'compiler.log').read_text()
    passed=result.returncode==0 and expected.exists() and all(str(path) in log for path in packages.values())
    if a.simulate:passed=passed and 'The simulation finished successfully.' in (out/'compiler.log').read_text()
    manifest={'model':a.model,'source_sha256':hashlib.sha256(snapshot.read_bytes()).hexdigest(),'compiler':subprocess.check_output(['omc','--version'],text=True).strip(),
              'MSL':'4.1.0','library_path':str(a.library_path),'verified_package_files':{n:str(p) for n,p in packages.items()},'compiler_options':a.compiler_options,'export_mode':'native-build-only' if a.build_native else ('simulation' if a.simulate else 'FMI2-'+a.fmu_type),'passed':passed,'wall_s':time.monotonic()-started,
              'extra_source_sha256':extra_sources,'extra_libraries':libraries,
              'requested_solver':a.solver,'simulation_flags':a.simulation_flags}
    if libraries:passed=passed and all(item['package_path'] in log for item in libraries);manifest['passed']=passed
    if passed:
        if a.build_native:
            runtime=out/'runtime';runtime.mkdir();members=[]
            for path in sorted(work.iterdir()):
                if not path.is_file() or not path.name.startswith(a.model):continue
                if path!=expected and path.suffix not in ('.xml','.json','.bin'):continue
                target=runtime/path.name;shutil.copy2(path,target)
                members.append({'path':path.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'bytes':target.stat().st_size})
            target=runtime/expected.name
            manifest.update(artifact=target.relative_to(out).as_posix(),artifact_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),runtime_members=members)
        else:
            target=out/expected.name;shutil.copyfile(expected,target);manifest.update(artifact=target.name,artifact_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest,indent=2))
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
