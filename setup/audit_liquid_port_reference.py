"""Read actual pinned-MSL property outputs; missing optimized columns fail closed."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re


def audit(folder,plan_path):
    folder=Path(folder);plan_path=Path(plan_path);plan=json.loads(plan_path.read_text());build=json.loads((folder/'manifest.json').read_text())
    if not build['passed'] or build['model']!=plan['caloric_reference_model']:raise ValueError('Matching successful property fixture required')
    csv_path=folder/build['artifact']
    if hashlib.sha256(csv_path.read_bytes()).hexdigest()!=build['artifact_sha256']:raise ValueError('Reference CSV hash mismatch')
    source=(folder/'CPSProcess.mo').read_text();water=source.split('package Water',1)[1].split('end Water;',1)[0]
    upstream_density=float(re.search(r'd_const\s*=\s*([0-9.eE+\-]+)',water).group(1))
    cp=float(re.search(r'cp_const\s*=\s*([0-9.eE+\-]+)',water).group(1))
    maxima={'upstream_relative_h_error':0.,'receiver_relative_h_error':0.,'receiver_relative_density_error':0.,'upstream_relative_density_error':0.,'mapped_temperature_difference_K':0.,'roundtrip_enthalpy_error_J_kg':0.}
    checks={'pinned_library_and_source':build['MSL']=='4.1.0' and hashlib.sha256((folder/'CPSProcess.mo').read_bytes()).hexdigest()==build['source_sha256'],
            'complete_declared_grid':True,'runtime_shifts_zero':True,'finite_primary_outputs':True,'upstream_constant_cp_observed':True}
    for name,sha in build['extra_source_sha256'].items():checks['pinned_library_and_source'] &= hashlib.sha256((folder/name).read_bytes()).hexdigest()==sha
    points=[];samples=0
    with csv_path.open() as stream:
        for row in csv.DictReader(stream):
            samples+=1;checks['runtime_shifts_zero'] &= float(row['temperatureShift'])==float(row['pressureShift'])==0.
            for i,T in enumerate(plan['temperatures_K'],1):
                for j,P in enumerate(plan['pressures_Pa'],1):
                    t=float(row[f'actualT[{i}]']);p=float(row[f'actualP[{j}]']);checks['complete_declared_grid'] &= t==T and p==P
                    v={name:float(row[f'{name}[{i},{j}]']) for name in ('upstreamH','receiverH','IF97H','mappedT','roundtripH','receiverDensity','IF97Density')}
                    checks['finite_primary_outputs'] &= all(math.isfinite(x) for x in v.values()) and v['IF97H']>0 and v['IF97Density']>0
                    errors={'upstream_relative_h_error':abs(v['upstreamH']-v['IF97H'])/abs(v['IF97H']),
                            'receiver_relative_h_error':abs(v['receiverH']-v['IF97H'])/abs(v['IF97H']),
                            'upstream_relative_density_error':abs(upstream_density-v['IF97Density'])/v['IF97Density'],
                            'receiver_relative_density_error':abs(v['receiverDensity']-v['IF97Density'])/v['IF97Density'],
                            'mapped_temperature_difference_K':abs(v['mappedT']-T),
                            'roundtrip_enthalpy_error_J_kg':abs(v['roundtripH']-v['upstreamH'])}
                    for name,value in errors.items():maxima[name]=max(maxima[name],value)
                    checks['upstream_constant_cp_observed'] &= abs(v['upstreamH']-cp*(T-273.15))<1e-7
                    if samples==1:points.append({'temperature_K':T,'pressure_Pa':P,**v,'temperature_only_energy_mismatch_J_kg':v['receiverH']-v['upstreamH'],**errors})
    checks.update(nonempty_actual_samples=samples>0,
                  declared_property_approximation=all(maxima[k]<=plan['maximum_reference_relative_enthalpy_error'] for k in ('upstream_relative_h_error','receiver_relative_h_error')) and all(maxima[k]<=plan['maximum_reference_relative_density_error'] for k in ('upstream_relative_density_error','receiver_relative_density_error')),
                  bounded_mapping_temperature=maxima['mapped_temperature_difference_K']<=plan['maximum_mapping_temperature_difference_K'],
                  exact_enthalpy_roundtrip=maxima['roundtrip_enthalpy_error_J_kg']<=plan['maximum_roundtrip_enthalpy_error_J_kg'],
                  temperature_only_negative_control_is_not_exact=any(abs(p['temperature_only_energy_mismatch_J_kg'])>1. for p in points))
    checks={k:bool(v) for k,v in checks.items()}
    return {'passed':all(checks.values()),'checks':checks,'maxima':maxima,'points':points,'csv_samples':samples,
            'upstream_density_kg_m3':upstream_density,'upstream_density_evidence':'Declared literal CPSProcess.Water.d_const in hash-verified compiler snapshot; not an additional CSV observation.',
            'scope':'Pinned-MSL liquid property/enthalpy coordinate check only; no upstream production or whole-factory qualification.',
            'whole_testbed_qualified':False,'source_sha256':build['extra_source_sha256'],'plan_sha256':hashlib.sha256(plan_path.read_bytes()).hexdigest(),
            'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path);parser.add_argument('--plan',type=Path,default=Path('configs/design/upstream_enthalpy_ports_v2.json'));parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    try:r=audit(args.folder,args.plan)
    except Exception as exc:r={'passed':False,'error':repr(exc),'whole_testbed_qualified':False}
    args.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps({k:v for k,v in r.items() if k!='points'},indent=2));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()
