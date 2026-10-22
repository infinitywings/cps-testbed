"""Isolate generated analytic-Jacobian callbacks; no physical qualification.

Rebuilds separate copies of the retained v4e FMU using its packaged CMake build.
Only callback registrations are changed; residual equations remain byte-bound.
"""
import argparse
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
PARENT=ROOT/'outputs/processnet_factory_analytic_jac_v4e_20261022/ProcessNet.fmu'
PARENT_SHA='080382ab15c61fcdc3bc6f467a02d3a85e139973e0e98d144ee4f01d69c1bfa6'
VARIANTS=('all','none','supply','other')
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2,allow_nan=False)


def registrations(text):
    supply=set()
    for match in re.finditer(r'void residualFunc(\d+)\(',text):
        variables=text[match.start():text.index('/* backup outputs */',match.start())]
        if 'supplyPumpFlow variable */) = xloc[' in variables:
            binding=re.search(r'nonLinearSystemData\[(\d+)\]\.equationIndex = '+match.group(1)+';',text)
            supply.add(int(binding.group(1)))
    all_ids={int(x) for x in re.findall(r'nonLinearSystemData\[(\d+)\]\.analyticalJacobianColumn = (?!NULL)',text)}
    if len(all_ids)!=24 or len(supply)!=3 or not supply<=all_ids:raise ValueError('Unexpected parent NLS layout')
    return all_ids,supply


def build(out,variant,parent=None,expected=None):
    if os.name=='nt' or not out.is_relative_to(ROOT/'outputs'):raise ValueError('Use isolated Linux build and workspace outputs')
    parent=PARENT if parent is None else parent.resolve()
    expected=PARENT_SHA if expected is None else expected
    if not parent.is_relative_to(ROOT/'outputs') or sha(parent)!=expected:raise ValueError('Parent diagnostic FMU changed')
    original=json.loads((parent.parent/'manifest.json').read_text())
    if (original['artifact_sha256']!=expected or original['compiler_options']!='-d=forceNLSanalyticJacobian'
            or original['model'] not in ('CPSFactoryCurveCache.Factory','CPSFactoryCurveCache.QuarterLitre','CPSFactoryCurveCache.OneLitre')
            or original['source_sha256']!=sha(ROOT/'models/processnet/CPSProcess.mo')
            or original['extra_source_sha256']!={name:sha(ROOT/'models/processnet'/name) for name in ('CPSFactorySupplyStorage.mo','CPSFactoryCurveCache.mo')}):
        raise ValueError('Parent physical/source build contract differs')
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(__file__,out/'driver_source.py')
    work=Path('/opt/cps-modelica/build')/(out.parent.name+'_'+variant)
    work.mkdir(exist_ok=False)
    with zipfile.ZipFile(parent) as archive:
        if any(not (work/name).resolve().is_relative_to(work.resolve()) for name in archive.namelist()):raise ValueError('Unsafe member')
        archive.extractall(work)
    source=work/'sources/ProcessNet_02nls.c';before=source.read_text()
    ids,supply=registrations(before)
    enabled={'all':ids,'none':set(),'supply':supply,'other':ids-supply}[variant]
    after=before
    for index in sorted(ids-enabled):
        for field,value in [('analyticalJacobianColumn','NULL'),('initialAnalyticalJacobian','NULL'),('jacobianIndex','-1')]:
            pattern=rf'(nonLinearSystemData\[{index}\]\.{field} = )[^;]+;'
            after,n=re.subn(pattern,lambda m:m.group(1)+value+';',after)
            if n!=1:raise ValueError('Nonunique callback registration')
    source.write_text(after)
    (out/'callback_registration.diff').write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='parent_02nls.c',tofile='variant_02nls.c')))
    # No changes outside the three registration fields above are admitted.
    strip=lambda s:re.sub(r'nonLinearSystemData\[\d+\]\.(?:analyticalJacobianColumn|initialAnalyticalJacobian|jacobianIndex) = [^;]+;','REGISTRATION',s)
    if strip(before)!=strip(after):raise ValueError('Residual or other generated source changed')
    commands=[['cmake','-S',str(work/'sources'),'-B',str(work/'build'),'-DRUNTIME_DEPENDENCIES_LEVEL=none'],
              ['cmake','--build',str(work/'build'),'--target','install','-j','4']]
    manifest={'at':datetime.now(timezone.utc).isoformat(),'variant':variant,'parent_fmu_sha256':expected,'parent':str(parent),
        'script_sha256':sha(__file__),'enabled_callbacks':sorted(enabled),'supply_callbacks':sorted(supply),
        'before_nls_sha256':hashlib.sha256(before.encode()).hexdigest(),'after_nls_sha256':sha(source),
        'only_callback_registrations_changed':True,'commands':commands,'work':str(work),'passed':False,
        'scope':'Controlled generated-runtime diagnostic; no Modelica equation, tolerance or permission change; not qualified.'}
    started=time.monotonic()
    try:
        for i,command in enumerate(commands):
            with (out/f'build_{i}.log').open('x') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
        target=out/'ProcessNet.fmu'
        with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as archive:
            for name in ('sources','resources','binaries'):
                for path in sorted((work/name).rglob('*')):
                    if path.is_file():archive.write(path,path.relative_to(work).as_posix())
            archive.write(work/'modelDescription.xml','modelDescription.xml')
        with zipfile.ZipFile(target) as archive:
            if archive.testzip():raise ValueError('Corrupt rebuilt FMU')
            if archive.read('sources/ProcessNet_02nls.c')!=source.read_bytes():raise ValueError('Rebuilt source differs')
        manifest.update(passed=True,fmu_sha256=sha(target),binary_sha256=sha(work/'binaries/linux64/ProcessNet.so'))
    except BaseException as exc:manifest.update(error=repr(exc),traceback=traceback.format_exc())
    manifest['wall_s']=time.monotonic()-started;write(out/'manifest.json',manifest)
    print(json.dumps(manifest),flush=True)
    return 0 if manifest['passed'] else 1


def probe(out,fmu):
    from sim.processnet.model_exchange import ModelExchange
    from sim.processnet.plant import initial_inputs
    from setup.qualify_supply_pump_storage import commands
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(__file__,out/'driver_source.py')
    result={'fmu_sha256':sha(fmu),'script_sha256':sha(__file__),'horizon_s':10.,'dt_s':.1,'tolerance':1e-10,
        'command_source_sha256':sha(ROOT/'setup/qualify_supply_pump_storage.py'),
        'passed':False,'scope':'Startup fault-isolation diagnostic, not component/full qualification.'}
    inputs=initial_inputs();inputs.update({'waterValves[4]':0.,'hotValves[4]':0.,'coldValves[4]':0.,
        'loadT[4]':298.15,'wet[4]':0.,'phaseSteam':0.,'phaseDrain':0.})
    model=None;refill=False;started=time.monotonic()
    try:
        with ModelExchange(fmu,inputs=inputs,tolerance=1e-10,max_step=.1) as model,(out/'trace.jsonl').open('x',buffering=1) as stream:
            names=[n for n,v in model.variables.items() if v.causality=='output' and v.type=='Real']
            state=model.read(names);stream.write(json.dumps({'time_s':0.,'physical':state})+'\n')
            for tick in range(100):
                if state['waterLevel']<.7:refill=True
                if state['waterLevel']>1.1:refill=False
                model.step(.1,commands(tick*.1,refill,False));state=model.read(names)
                stream.write(json.dumps({'time_s':round((tick+1)*.1,8),'physical':state})+'\n')
            result.update(passed=True,completed_s=model.time)
    except BaseException as exc:result.update(error=repr(exc),traceback=traceback.format_exc(),completed_s=model.time if model else None)
    result['wall_s']=time.monotonic()-started;write(out/'result.json',result);print(json.dumps(result),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['build','probe']);p.add_argument('output',type=Path)
    p.add_argument('--variant',choices=VARIANTS);p.add_argument('--fmu',type=Path)
    p.add_argument('--parent',type=Path);p.add_argument('--parent-sha256');a=p.parse_args()
    if a.stage=='build':
        if a.variant is None:p.error('--variant required')
        if (a.parent is None)!=(a.parent_sha256 is None):p.error('Supply both --parent and --parent-sha256')
        raise SystemExit(build(a.output.resolve(),a.variant,a.parent,a.parent_sha256))
    if a.fmu is None:p.error('--fmu required')
    raise SystemExit(probe(a.output.resolve(),a.fmu.resolve()))
