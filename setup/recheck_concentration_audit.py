"""Apply only the verified scalar-serialization/output-name audit repair to frozen evidence."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args();study=a.study.resolve()
    plan=json.loads((study/'plan.json').read_text());statuses=json.loads((study/'execution.json').read_text())
    if set(statuses)!={r['id'] for r in plan['runs']} or any(statuses.values()):raise RuntimeError('All frozen runs must complete before audit repair')
    for name,digest in plan['source_hashes'].items():
        if hashlib.sha256((study/'frozen_source'/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('Frozen source changed: '+name)
    if hashlib.sha256((study/'ProcessNet.fmu').read_bytes()).hexdigest()!=plan['fmu_sha256']:raise RuntimeError('FMU changed')
    old=(study/'frozen_source/setup/audit_concentration.py').read_text();new=(ROOT/'setup/audit_concentration.py').read_text()
    replacements=[
        ("    return {'passed':all(checks.values()),'checks':checks,\n            'source':", "    checks={k:bool(v) for k,v in checks.items()}\n    return {'passed':all(checks.values()),'checks':checks,\n            'source':"),
        ("    return {'passed':all(checks.values()),'checks':checks,'maximum_errors':maximum", "    checks={k:bool(v) for k,v in checks.items()};maximum={k:float(v) for k,v in maximum.items()}\n    return {'passed':all(checks.values()),'checks':checks,'maximum_errors':maximum"),
        ("def final_audit(study):", "def final_audit(study, output_name='audit.json'):\n    if Path(output_name).name!=output_name or not output_name.endswith('.json'):\n        raise ValueError('Audit output must be a JSON basename')"),
        ("(study/'audit.json').write_text", "(study/output_name).write_text"),
        ("p.add_argument('--study',type=Path,required=True);a=p.parse_args();print(json.dumps(final_audit(a.study),indent=2))", "p.add_argument('--study',type=Path,required=True);p.add_argument('--output-name',default='audit.json');a=p.parse_args();print(json.dumps(final_audit(a.study,a.output_name),indent=2))")]
    expected=old
    for before,after in replacements:
        if expected.count(before)!=1:raise RuntimeError('Unexpected audit source shape')
        expected=expected.replace(before,after)
    if expected!=new:raise RuntimeError('Unapproved non-serialization audit difference')
    revision=study/'audit_revision_v2';revision.mkdir(exist_ok=False)
    source=revision/'audit_concentration_v2.py';shutil.copyfile(ROOT/'setup/audit_concentration.py',source)
    (revision/'changes.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='frozen_audit_v1.py',tofile='audit_v2.py')))
    metadata={'frozen_sources_verified':len(plan['source_hashes']),'fmu_sha256':plan['fmu_sha256'],
              'original_audit_sha256':plan['source_hashes']['setup/audit_concentration.py'],
              'revised_audit_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'criteria_unchanged':True,'permitted_changes':'Native bool/float serialization plus a validated versioned output filename; no equation, criterion or result modification.'}
    (revision/'manifest.json').write_text(json.dumps(metadata,indent=2))
    with (revision/'audit.log').open('w') as stream:
        result=subprocess.run([sys.executable,str(source),'--study',str(study),'--output-name','audit_v2.json'],stdout=stream,stderr=subprocess.STDOUT)
    if result.returncode:return result.returncode
    report=json.loads((study/'audit_v2.json').read_text());print(json.dumps({'passed':report['passed'],'checks':report['checks'],'effects':report['effects'],'refinement':report['refinement']},indent=2))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
