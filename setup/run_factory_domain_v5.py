"""Version-5 admission adapter reusing the unchanged storage-study stages.

Only this entry point admits the new runtime. Explicit v5 checks replace the
v4 stage module's check function for this process and are restored afterward;
no old design or artifact is rewritten or accepted as a v5 result.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup import run_factory_storage_v4 as storage
from setup import run_factory_comparison_v2 as base
from setup.audit_factory_domain_regression import audit as audit_regression
from setup.factory_calibration_policy import CONTRACT, installed_calibrator
from sim.runner.contracts import digest
from sim.runner.engine import write_json

sha = storage.sha
POLICY_FILES = storage.POLICY_FILES + (
    'setup/run_factory_domain_v5.py', 'setup/audit_factory_domain_regression.py',
    'setup/prepare_factory_domain_gate.py', 'setup/qualify_factory_domain_guard.py',
    'sim/processnet/state_domains.py', 'docs/scenarios/FACTORY_CVODE_TRIAL_DOMAIN_V5.md')


def prepare(out, gate):
    m = json.loads((gate/'manifest.json').read_text())
    if m['version'] != 5 or 'domain_repair' not in m:
        raise ValueError('A qualified v5 physical/replay gate is required')
    regression = Path(m['domain_repair']['regression_directory'])
    checked = audit_regression(regression)
    if not checked['passed']:
        raise ValueError('Full four-case domain regression failed')
    base.prepare(out, gate)
    (out/'base_design_template.json').write_bytes((out/'design.json').read_bytes())
    write_json(out/'independent_domain_regression_audit.json', checked)
    d = json.loads((out/'design.json').read_text())
    d.update(version=5, **storage.partitions())
    d['storage_policy'] = {'id':'trial-domain-backend-v5', 'calibration':CONTRACT,
        'source_hashes':{p:sha(ROOT/p) for p in POLICY_FILES},
        'training_reuse':False, 'lock_before_holdout':True,
        'pool_lifecycle':'One registry pool created synchronously before concurrent cells'}
    d['domain_regression'] = {'directory':str(regression),
        'manifest_sha256':sha(regression/'manifest.json'),
        'gate_sha256':sha(regression/'domain_regression_gate.json'),
        'independent_readback_sha256':sha(out/'independent_domain_regression_audit.json')}
    d['interpretation'] = 'Explicit trial-domain runtime repair attempt, same planned seeds including both original calibration failures; all data/models regenerated, all old failures retained, no native robot claim'
    storage.validate_design(d)
    write_json(out/'design.json', d)
    (out/'design.sha256').write_text(digest(d))
    with zipfile.ZipFile(out/'storage_policy_sources.zip', 'x', zipfile.ZIP_DEFLATED) as z:
        for p, expected in d['storage_policy']['source_hashes'].items():
            data = (ROOT/p).read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError('Policy source changed during snapshot')
            z.writestr(p, data)
    print(json.dumps({'prepared_v5':str(out), 'design':digest(d), 'normal_counts':{k:len(v) for k,v in d['normal'].items()}}), flush=True)


def check(out):
    d = base.check_design(out)
    storage.validate_design(d)
    policy = d['storage_policy']
    if (d['version'] != 5 or policy['id'] != 'trial-domain-backend-v5'
            or policy['calibration'] != CONTRACT or policy['training_reuse'] is not False
            or policy['lock_before_holdout'] is not True
            or set(policy['source_hashes']) != set(POLICY_FILES)):
        raise ValueError('Version-5 policy contract changed')
    with zipfile.ZipFile(out/'storage_policy_sources.zip') as z:
        expected = policy['source_hashes']
        if len(z.namelist()) != len(expected) or set(z.namelist()) != set(expected):
            raise ValueError('Policy snapshot membership changed')
        for p, value in expected.items():
            if sha(ROOT/p) != value or hashlib.sha256(z.read(p)).hexdigest() != value:
                raise ValueError('Frozen v5 policy source changed: '+p)
    reg = d['domain_regression']
    folder = Path(reg['directory'])
    if (sha(folder/'manifest.json') != reg['manifest_sha256']
            or sha(folder/'domain_regression_gate.json') != reg['gate_sha256']
            or sha(out/'independent_domain_regression_audit.json') != reg['independent_readback_sha256']
            or not json.loads((out/'independent_domain_regression_audit.json').read_text())['passed']):
        raise ValueError('Full domain regression admission changed')
    return d


@contextmanager
def admitted_stages():
    original = storage.check
    try:
        storage.check = check
        yield
    finally:
        storage.check = original


def audit(out):
    from setup import audit_factory_storage_v4 as old_audit
    original = old_audit.check
    try:
        old_audit.check = check
        with admitted_stages():
            result = old_audit.audit(out)
        result['version'] = 5
        result['domain_regression'] = audit_regression(Path(check(out)['domain_regression']['directory']))
        result['artifact_audit_passed'] &= result['domain_regression']['passed']
        return result
    finally:
        old_audit.check = original


def report(out, audit_path, output):
    from setup.report_factory_comparison_v2 import report as base_report
    check(out)
    checked = json.loads(audit_path.read_text())
    if checked['version'] != 5 or not checked['domain_regression']['passed']:
        raise ValueError('A v5 audit is required')
    with tempfile.TemporaryDirectory(prefix='cps-v5-report-',dir=ROOT/'outputs') as tmp:
        path = Path(tmp)/'report.md'
        base_report(out, audit_path, path, title_version='v5', extra_scope=
            'The actual FMU is unchanged; invalid property-domain solver trials are rejected before FMI evaluation. '
            'Full original-failure, physical and replay gates precede regenerated data and refitted models. '
            'The same six/twenty/eight normal partitions and all24 matched-budget cells remain required. '
            'Both original failing calibration seeds remain included. All previous failures and nulls are retained.')
        text = path.read_text()
    old = 'Reproduction uses setup/run_factory_comparison_v2.py and setup/audit_factory_comparison_v2.py with an explicit qualified effect-gate path. V1 artifacts remain historical and were not relabelled as v2 evidence.'
    if old not in text:
        raise ValueError('Report reproduction template changed')
    text = text.replace(old, 'Reproduction uses `setup/run_factory_domain_v5.py`: prepare with the qualified effect gate, then normal, train, lock, holdout, qualify, freeze and run. Use this entry point\'s audit and report stages for the version-5 outputs. Each stage preserves failures and runs once.')
    with output.open('x', encoding='utf-8') as stream:
        stream.write(text)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=('prepare',)+storage.STAGES+('audit','report'))
    p.add_argument('directory', type=Path)
    p.add_argument('--effect-gate', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--audit', type=Path)
    a = p.parse_args()
    out = a.directory.resolve()
    if not out.is_relative_to(ROOT/'outputs'):
        p.error('Use workspace outputs')
    if a.stage == 'prepare':
        if a.effect_gate is None:
            p.error('--effect-gate required')
        prepare(out, a.effect_gate.resolve())
    elif a.stage == 'audit':
        result = audit(out)
        target = a.output or out/'audit.json'
        with target.open('x') as stream:
            json.dump(result, stream, indent=2)
        raise SystemExit(0 if result['artifact_audit_passed'] else 1)
    elif a.stage == 'report':
        report(out, a.audit or out/'audit.json', a.output or out/'REPORT.md')
    else:
        with admitted_stages():
            storage.execute(a.stage, out)
