"""Inspect actual unshifted trial Jacobians without promoting physical spectra."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from scipy.linalg import eigvals


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--xml',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes());path=a.probe/'owner/jacobians.jsonl'
    hashes={str(path):sha(path),str(a.xml):sha(a.xml)};records=[json.loads(s) for s in path.read_text().splitlines()]
    names={int(v.get('classIndex')):v.get('name') for v in ET.parse(a.xml).getroot().find('ModelVariables') if v.get('classType')=='rSta'}
    summaries=[];matrices=[];checks={'exact_three_records':len(records)==3,'all_returned_success':True,'all_observer_fingerprints_unchanged':True,'finite_and_valid_shapes':True}
    for record in records:
        n=record['n'];m=np.asarray(record['matrix']).reshape((n,n),order='F');y=np.asarray(record['y'])
        scale=np.maximum(np.abs(y),np.asarray(record['atol'])/np.asarray(record['rtol']))
        valid=(m.shape==(n,n) and n==len(names) and np.isfinite(m).all() and np.isfinite(scale).all() and (scale>0).all())
        checks['finite_and_valid_shapes'] &= bool(valid);checks['all_returned_success'] &= record['return_code']==0
        checks['all_observer_fingerprints_unchanged'] &= record['observer_memory_unchanged']
        if not valid:raise ValueError('Invalid captured Jacobian')
        scaled=m*scale[None,:]/scale[:,None];matrices.append(scaled);spectrum=eigvals(scaled)
        candidates=[complex(v) for v in spectrum if abs(v.imag)>1 and v.real<0]
        weak=sorted(candidates,key=lambda z:abs(z.real)/abs(z))[:8]
        peak=np.unravel_index(np.argmax(np.abs(scaled)),scaled.shape)
        summaries.append({'sequence':record['sequence'],'time_s':record['time_s'],'h':record['h'],'cj':record['cj'],
            'context_before':record['context_before'],'context_after':record['context_after'],'old_context_after':record['old_context_after'],
            'original_restored_y':record['original_restored_y'],'original_restored_yp':record['original_restored_yp'],
            'scaled_frobenius_norm':float(np.linalg.norm(scaled)),'peak_scaled_entry':float(scaled[peak]),
            'peak_entry_xml_names':[names.get(peak[0]),names.get(peak[1])],
            'spectral_real_range':[float(spectrum.real.min()),float(spectrum.real.max())],
            'maximum_absolute_imaginary_rate':float(np.max(np.abs(spectrum.imag))),
            'positive_real_eigenvalues_gt_1e_3':int(np.sum(spectrum.real>1e-3)),
            'weakly_damped_computed_pairs':[{'real':z.real,'imaginary':z.imag,'damping_ratio_proxy':abs(z.real)/abs(z)} for z in weak]})
        with (out/f'spectrum_{record["sequence"]}.csv').open('x',newline='') as stream:
            writer=csv.writer(stream);writer.writerow(['real','imaginary']);writer.writerows(zip(spectrum.real,spectrum.imag))
    comparisons=[{'first':i+1,'second':i+2,'scaled_relative_matrix_difference':float(np.linalg.norm(b-a)/max(np.linalg.norm(a),np.finfo(float).tiny)),
        'relative_state_change':float(np.linalg.norm(np.asarray(records[i+1]['y'])-np.asarray(records[i]['y']))/max(np.linalg.norm(records[i]['y']),1))}
        for i,(a,b) in enumerate(zip(matrices,matrices[1:]))]
    checks['input_bytes_unchanged']=all(sha(Path(p))==h for p,h in hashes.items())
    report={'capture_checks_passed':all(checks.values()),'checks':checks,'matrices':summaries,'nearby_matrix_comparisons':comparisons,
        'scope':'Actual numerical operators at solver trial points; computed spectra are not validated physical poles or attack effects',
        'input_sha256':hashes,'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(not report['capture_checks_passed'])


if __name__=='__main__':main()
