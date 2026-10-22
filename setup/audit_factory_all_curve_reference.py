"""Read both actual pump curves from a dynamic MSL-reference comparison."""
import argparse,csv,hashlib,json,math
from pathlib import Path


def audit(root):
    m=json.loads((root/'manifest.json').read_text())
    path=root/m['artifact'];csv_sha=hashlib.sha256(path.read_bytes()).hexdigest()
    if not m['passed'] or m['model']!='CPSFactoryAllCurveCache.CurveEquivalence' or csv_sha!=m['artifact_sha256']:
        raise ValueError('Reference build/result identity differs')
    with path.open(newline='') as stream:rows=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(stream)]
    if len(rows)<61 or rows[0]['time']!=0 or rows[-1]['time']!=6:raise ValueError('Incomplete scan')
    results={};checks={}
    for name,knots in [('utility',[0.,.0006,.0014]),('product',[0.,.00002,.00006])]:
        q=[r[name+'.volumeFlow'] for r in rows]
        ref=[r[name+'.referenceHead'] for r in rows];cached=[r[name+'.cachedHead'] for r in rows]
        if not all(math.isfinite(v) for v in q+ref+cached):raise ValueError('Nonfinite curve output')
        errors=[abs(a-b) for a,b in zip(ref,cached)]
        local={'reference_agreement':all(e<=1e-9+1e-12*abs(a) for a,e in zip(ref,errors)),
            'lower_linear_tail':min(q)<knots[0], 'upper_linear_tail':max(q)>1000,
            'interpolation_interior':sum(knots[0]<v<knots[-1] for v in q)>=8}
        for i,knot in enumerate(knots):
            local[f'knot_{i}_left']=any(knot-1.1e-12<=v<knot for v in q)
            local[f'knot_{i}_right']=any(knot<v<=knot+1.1e-12 for v in q)
        checks.update({name+'_'+k:v for k,v in local.items()})
        results[name]={'knots':knots,'checks':local,'max_absolute_head_difference':max(errors),
            'max_scaled_difference':max(e/(1e-9+1e-12*abs(a)) for a,e in zip(ref,errors))}
    return {'passed':all(checks.values()),'rows':len(rows),'curves':results,'checks':checks,'csv_sha256':csv_sha,
        'scope':'Dynamic curve arithmetic/reference agreement only; no factory or runtime qualification.',
        'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.directory)
    with a.output.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
