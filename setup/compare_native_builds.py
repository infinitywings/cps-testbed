"""Compare two native builds' generated equations/variables, ignoring source positions.

Offline reader; runs no model. Passing means the generated model is identical in
equations, variable kinds/order and XML start values; it does not prove the
binaries are bytewise identical.
"""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def load(build):
    model=json.loads((build/'manifest.json').read_text())['model'];runtime=build/'runtime'
    info=json.loads((runtime/(model+'_info.json')).read_text())
    equations=[{k:v for k,v in e.items() if k!='source'} for e in info['equations']]
    variables={n:{k:v for k,v in d.items() if k!='source'} for n,d in info['variables'].items()}
    xml=[]
    for v in ET.parse(runtime/(model+'_init.xml')).getroot().find('ModelVariables'):
        attrs={k:v.get(k) for k in ('name','valueReference','variability','causality','classIndex','classType','isValueChangeable','alias','aliasVariable')}
        child=next(iter(v),None);attrs['value']=dict(child.attrib) if child is not None else {}
        xml.append(attrs)
    return model,equations,variables,xml,[runtime/(model+'_info.json'),runtime/(model+'_init.xml')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    rm,re_,rv,rx,rf=load(a.reference);cm,ce,cv,cx,cf=load(a.candidate)
    hashes={str(x):sha(x) for x in rf+cf}
    differing=[i for i,(x,y) in enumerate(zip(re_,ce)) if x!=y]
    xml_diff=[i for i,(x,y) in enumerate(zip(rx,cx)) if x!=y]
    checks={'same_model':rm==cm,'same_equation_count':len(re_)==len(ce),'identical_equations':len(re_)==len(ce) and not differing,
        'identical_variables':rv==cv,'same_xml_variable_count':len(rx)==len(cx),'identical_xml_variables':len(rx)==len(cx) and not xml_diff}
    checks['input_bytes_unchanged']=all(sha(Path(k))==v for k,v in hashes.items())
    report={'passed':all(checks.values()),'checks':checks,'reference_model':rm,'candidate_model':cm,
        'equations':[len(re_),len(ce)],'first_differing_equations':[{'reference':re_[i],'candidate':ce[i]} for i in differing[:3]],
        'first_differing_xml':[{'reference':rx[i],'candidate':cx[i]} for i in xml_diff[:3]],
        'variables_only_in_reference':sorted(set(rv)-set(cv))[:20],'variables_only_in_candidate':sorted(set(cv)-set(rv))[:20],
        'scope':'Generated-model identity ignoring source file positions; not a bytewise binary or runtime comparison',
        'input_sha256':hashes,'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ('passed','checks','equations')},indent=2))
    raise SystemExit(not report['passed'])


if __name__=='__main__':main()
