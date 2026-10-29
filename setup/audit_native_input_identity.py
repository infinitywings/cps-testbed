"""Compiled source parameter/state identity; separate from dynamic admission."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from setup.compare_wet_line_parameters import equal


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def read(xml,values):
    computed=json.loads(values.read_text());variables=list(ET.parse(xml).getroot().find('ModelVariables'))
    prefixes=('source.','feed[','receiver[','system.')
    params={}
    for v in variables:
        name=v.get('name')
        if name.startswith(prefixes) and v.get('variability') in ('parameter','constant'):
            value=list(v)[0];params[name]={'type':value.tag,'value':value.get('start',computed['values'].get(name))}
    states=sorted(v.get('name') for v in variables if v.get('classType')=='rSta')
    return params,states,computed['complete_parameter_readback'] and computed['setup_sha256']==sha(xml)


def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--candidate-values',type=Path,required=True);p.add_argument('--reference-values',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output
    out.mkdir(parents=True,exist_ok=False);source=Path(__file__).read_bytes();(out/'executed_reader.py').write_bytes(source)
    inputs=[a.candidate,a.reference,a.candidate_values,a.reference_values];hashes={str(p):sha(p) for p in inputs}
    cp,cs,cv=read(a.candidate,a.candidate_values);rp,rs,rv=read(a.reference,a.reference_values)
    missing=sorted(rp.keys()-cp.keys());added=sorted(cp.keys()-rp.keys());common=sorted(cp.keys()&rp.keys())
    differences=[{'name':n,'reference':rp[n],'candidate':cp[n]} for n in common if not equal(rp[n],cp[n])]
    checks={'complete_native_computed_readbacks':cv and rv,'all_reference_parameters_present':not missing,
        'no_parameter_changes':not differences,'same_72_physical_states':cs==rs and len(cs)==72,
        'unchanged_inputs':all(sha(Path(p))==h for p,h in hashes.items()) and source==Path(__file__).read_bytes()}
    report={'compiled_identity_passed':all(checks.values()),'checks':checks,'reference_parameters':len(rp),'candidate_parameters':len(cp),
        'missing':missing,'added':added,'differences':differences,'physical_states':cs,
        'input_sha256':hashes,'scope':'Compiled source physical parameters and selected state identity only',
        'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['compiled_identity_passed'] else 1)


if __name__=='__main__':main()
