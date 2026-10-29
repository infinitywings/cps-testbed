"""Run relevant numerical/interface tests with a persistent verification record."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
TESTS=['tests.test_native_read_bindings','tests.test_native_input_registry','tests.test_native_input_receipts','tests.test_native_step_clock','tests.test_bounded_jacobian','tests.test_fmi_radau_driver','tests.test_fmi_internal_steps','tests.test_fmi_state_nominals','tests.test_cvode_error_summary',
    'tests.test_processnet_state_domains','tests.test_processnet_fmi_contract',
    'tests.test_materialflow_finite_feed','tests.test_wet_source_reference_guards',
    'tests.test_wet_production_failure_audit','tests.test_wet_export_failure_guards']


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped verification output required')
    out.mkdir(parents=True,exist_ok=False);tmp=out/'temporary';tmp.mkdir();tempfile.tempdir=str(tmp)
    (out/'executed_runner.py').write_bytes(Path(__file__).read_bytes())
    files=[ROOT/(name.replace('.','/')+'.py') for name in TESTS]
    files+=list((ROOT/'sim/processnet').glob('*.py'))+[ROOT/'setup/check_wet_source_me.py',ROOT/'sim/materialflow/wet_source_owner.py']
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    before={str(f.relative_to(ROOT)):digest(f) for f in files}
    with (out/'unittest.log').open('x') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(TESTS))
    unchanged=all(digest(ROOT/name)==value for name,value in before.items())
    record={'passed':result.wasSuccessful() and unchanged,'tests_run':result.testsRun,'errors':len(result.errors),
        'failures':len(result.failures),'source_unchanged':unchanged,'source_sha256':before,'whole_testbed_qualified':False}
    (out/'result.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({k:v for k,v in record.items() if k!='source_sha256'}));raise SystemExit(0 if record['passed'] else 1)


if __name__=='__main__':main()
