"""Bind a selective-Jacobian FMU to its actual Modelica and runtime provenance.

Packaging validates source changes; it does not grant physical qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.diagnose_factory_nls_selection import registrations
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()


def package(parent,selection,out):
    if any(not p.is_relative_to(ROOT/'outputs') for p in (parent,selection,out)):raise ValueError('Workspace outputs required')
    pm=json.loads((parent/'manifest.json').read_text());sm=json.loads((selection/'manifest.json').read_text())
    if (not pm['passed'] or not sm['passed'] or sm['variant']!='other'
            or sha(parent/'ProcessNet.fmu')!=pm['artifact_sha256'] or pm['artifact_sha256']!=sm['parent_fmu_sha256']
            or sha(selection/'ProcessNet.fmu')!=sm['fmu_sha256']
            or sha(selection/'driver_source.py')!=sm['script_sha256']):raise ValueError('Build/selection provenance mismatch')
    with zipfile.ZipFile(parent/'ProcessNet.fmu') as a,zipfile.ZipFile(selection/'ProcessNet.fmu') as b:
        names={i.filename for i in a.infolist() if not i.is_dir()}
        if names!={i.filename for i in b.infolist() if not i.is_dir()}:raise ValueError('FMU membership changed')
        changed=[n for n in sorted(names) if a.read(n)!=b.read(n)]
        allowed={'sources/ProcessNet_02nls.c','binaries/linux64/ProcessNet.so'}
        if set(changed)!=allowed:raise ValueError('Unexpected FMU changes: '+str(changed))
        before=a.read('sources/ProcessNet_02nls.c').decode();after=b.read('sources/ProcessNet_02nls.c').decode()
        ids,supply=registrations(before)
        strip=lambda s:re.sub(r'nonLinearSystemData\[\d+\]\.(?:analyticalJacobianColumn|initialAnalyticalJacobian|jacobianIndex) = [^;]+;','REGISTRATION',s)
        if strip(before)!=strip(after):raise ValueError('Generated residual equations changed')
        for index in ids:
            for field in ('analyticalJacobianColumn','initialAnalyticalJacobian','jacobianIndex'):
                pattern=rf'nonLinearSystemData\[{index}\]\.{field} = ([^;]+);'
                actual=re.search(pattern,after).group(1)
                expected=('NULL' if field!='jacobianIndex' else '-1') if index in supply else re.search(pattern,before).group(1)
                if actual!=expected:raise ValueError('Unexpected callback selection')
        if sm['enabled_callbacks']!=sorted(ids-supply) or sm['supply_callbacks']!=sorted(supply):raise ValueError('Selection metadata differs')
        if hashlib.sha256(b.read('binaries/linux64/ProcessNet.so')).hexdigest()!=sm['binary_sha256']:raise ValueError('Binary hash differs')
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(selection/'ProcessNet.fmu',out/'ProcessNet.fmu')
    for name in ('CPSProcess.mo',*pm['extra_source_sha256']):
        expected=pm['source_sha256'] if name=='CPSProcess.mo' else pm['extra_source_sha256'][name]
        if sha(parent/name)!=expected:raise ValueError('Modelica snapshot differs')
        shutil.copyfile(parent/name,out/name)
    manifest={k:pm[k] for k in ('model','source_sha256','compiler','MSL','library_path','verified_package_files','compiler_options','export_mode','extra_source_sha256')}
    manifest.update(passed=True,artifact='ProcessNet.fmu',artifact_sha256=sha(out/'ProcessNet.fmu'),
        runtime_selection={'contract':'non-supply-analytic-jacobians-v1','parent':str(parent),'selection':str(selection),
            'parent_manifest_sha256':sha(parent/'manifest.json'),'selection_manifest_sha256':sha(selection/'manifest.json'),
            'enabled_callbacks':sorted(ids-supply),'supply_finite_difference_callbacks':sorted(supply),
            'only_changed_members':changed,'remaining_generated_equations_unchanged':True,
            'packager_sha256':sha(__file__)},scope='Source/provenance packaging only; component/full/replay qualification remains required.')
    shutil.copyfile(__file__,out/'packager_source.py')
    with (out/'manifest.json').open('x') as f:json.dump(manifest,f,indent=2)
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
    p.add_argument('--selection',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();package(a.parent.resolve(),a.selection.resolve(),a.output.resolve())
