"""Independent exact line parameter/state identity after controller extraction."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from setup.compare_wet_line_parameters import equal,parameters


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--candidate-values',type=Path,required=True);p.add_argument('--reference-values',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    hashes={str(path):sha(path) for path in [a.candidate,a.reference,a.candidate_values,a.reference_values]}
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes());entries={};states={};checks={}
    for label,xml,values in [('reference',a.reference,a.reference_values),('candidate',a.candidate,a.candidate_values)]:
        data=json.loads(values.read_text());checks[label+'_computed_readback']=data['complete_parameter_readback'] and data['setup_sha256']==sha(xml)
        entries[label]=parameters(xml,'line',data['values']);states[label]=sorted(v.get('name') for v in ET.parse(xml).getroot().find('ModelVariables') if v.get('classType')=='rSta')
    r=entries['reference'];c=entries['candidate'];difference=[{'name':n,'reference':r[n],'candidate':c[n]}
        for n in r.keys()&c.keys() if not equal(r[n],c[n])]
    checks.update(same_parameter_names=r.keys()==c.keys(),same_parameter_values=not difference,same_state_selection=states['reference']==states['candidate'])
    checks['input_bytes_unchanged']=all(sha(Path(name))==digest for name,digest in hashes.items())
    report={'compiled_identity_passed':all(checks.values()),'checks':checks,'reference_parameters':len(r),'candidate_parameters':len(c),
        'differences':difference,'reference_states':len(states['reference']),'candidate_states':len(states['candidate']),
        'input_sha256':hashes,'selected_states':states,
        'scope':'Compiled legacy line identity only; dynamic equivalence remains separate','whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));raise SystemExit(0 if report['compiled_identity_passed'] else 1)


if __name__=='__main__':main()
