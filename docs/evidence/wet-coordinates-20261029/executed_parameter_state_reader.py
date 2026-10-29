"""Compare compiled parameter values of a source-matched line against frozen v15.

This is a parameter identity check, not a physical or runtime-equivalence proof.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def parameters(path,prefix,computed):
    result={}
    for v in ET.parse(path).getroot().find('ModelVariables'):
        name=v.attrib['name']
        if name.startswith(prefix+'.') and v.attrib.get('variability') in ['constant','parameter']:
            child=list(v)[0]
            result[name[len(prefix)+1:]]={'type':child.tag,'value':child.attrib.get('start',computed.get(name))}
    return result


def equal(a,b):
    if a['type']!=b['type']:return False
    if a['value'] is None or b['value'] is None:return False
    if a['type']=='Real':
        return math.isclose(float(a['value']),float(b['value']),rel_tol=1e-12,abs_tol=1e-12)
    return a['value']==b['value']


def main():
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--candidate',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--reference-values',type=Path);p.add_argument('--candidate-values',type=Path)
    p.add_argument('--section',choices=['idle','loop','transfer'],default='idle')
    p.add_argument('--require-pump-pt-states',action='store_true')
    p.add_argument('--plan',type=Path,default=Path('configs/design/wet_startup_cuts_v14.json'));a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    source=Path(__file__).read_bytes();(a.output/'executed_reader.py').write_bytes(source)
    protocol=json.loads(a.plan.read_text())
    plan=protocol['idle_line_control'] if a.section=='idle' else protocol['line_subcut_controls'][a.section]
    rhash=sha(a.reference);chash=sha(a.candidate)
    extra={};value_checks={}
    for label,path,xml in [('reference',a.reference_values,a.reference),('candidate',a.candidate_values,a.candidate)]:
        data=json.loads(path.read_text()) if path else {}
        extra[label]=data.get('values',{})
        value_checks[label+'_computed_readback_identity']=bool(data) and data.get('complete_parameter_readback') is True and data.get('setup_sha256')==sha(xml)
    reference=parameters(a.reference,'A',extra['reference']);candidate=parameters(a.candidate,'line',extra['candidate'])
    if a.section!='idle':
        components=plan['reference_components']
        reference={n:v for n,v in reference.items() if n.split('.')[0] in components}
    common=sorted(reference.keys()&candidate.keys());allowed=plan['allowed_parameter_difference']
    unexpected=[{'parameter':n,'reference':reference[n],'candidate':candidate[n]}
        for n in common if n not in allowed and not equal(reference[n],candidate[n])]
    missing=sorted(reference.keys()-candidate.keys());added=sorted(candidate.keys()-reference.keys())
    allowed_ok=all(n in reference and n in candidate and float(reference[n]['value'])==values[0]
        and float(candidate[n]['value'])==values[1] for n,values in allowed.items())
    checks={'frozen_reference_xml':rhash==plan['reference_xml_sha256'],
        **value_checks,
        'all_reference_parameters_present':bool(reference) and not missing,
        'no_unexpected_difference':not unexpected,'only_declared_schedule_change':allowed_ok,
        'input_bytes_unchanged':rhash==sha(a.reference) and chash==sha(a.candidate)}
    state_sets={}
    for label,path,prefix in [('reference',a.reference,'A'),('candidate',a.candidate,'line')]:
        state_sets[label]=sorted(v.attrib['name'][len(prefix)+1:] for v in ET.parse(path).getroot().find('ModelVariables')
            if v.attrib['name'].startswith(prefix+'.') and v.attrib.get('classType')=='rSta'
            and (a.section=='idle' or v.attrib['name'][len(prefix)+1:].split('.')[0] in plan['reference_components']))
    if a.require_pump_pt_states:
        q='recirculation.mover.vol.dynBal.'
        checks['requested_pump_pt_states_selected']=all(q+'medium.'+f in state_sets['candidate'] for f in ['p','T'])
        checks['mass_energy_coordinates_replaced']=all(q+f not in state_sets['candidate'] for f in ['m','U'])
    (a.output/'all_parameter_values.json').write_text(json.dumps({'reference':reference,'candidate':candidate},indent=2)+'\n')
    report={'passed':all(checks.values()),'scope':'compiled line parameter identity only; not dynamic or whole-factory admission',
        'checks':checks,'reference_xml_sha256':rhash,'candidate_xml_sha256':chash,
        'reference_count':len(reference),'candidate_count':len(candidate),'common_count':len(common),
        'missing_reference_parameters':missing,'added_candidate_parameters':added,
        'unexpected_differences':unexpected,'allowed_schedule_change':allowed,
        'selected_state_count':{k:len(v) for k,v in state_sets.items()},
        'actual_pump_states':{k:[n for n in v if 'recirculation.mover.vol.dynBal.' in n] for k,v in state_sets.items()},
        'reader_sha256':hashlib.sha256(source).hexdigest(),'whole_testbed_qualified':False}
    (a.output/'readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':main()
