"""Declare a new physical gate using explicitly audited historical sources.

The old gate remains an old-runtime result. Its source bytes must match either
the unchanged workspace or verified archived members before the historical
reader is given that source context. New execution always binds current code.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup import run_factory_comparison_v2 as base
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.contracts import digest
from sim.runner.engine import source_manifest, write_json


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bind_historical_sources(expected, archive):
    manifest = json.loads((archive/'manifest.json').read_text())
    result = {}
    checked_bundles = set()
    for name, value in expected.items():
        current = ROOT/name
        if current.is_file() and sha(current) == value:
            result[name] = {'sha256': value, 'origin': 'unchanged_current_bytes'}
            continue
        selected = next((b for b in manifest['bundles'] if b.get('members', {}).get(name) == value), None)
        if selected is None:
            raise ValueError('Historical source unavailable: '+name)
        path = ROOT/selected['path']
        if str(path) not in checked_bundles:
            if sha(path) != selected['sha256']:
                raise ValueError('Historical source archive changed')
            checked_bundles.add(str(path))
        with zipfile.ZipFile(path) as z:
            if hashlib.sha256(z.read(name)).hexdigest() != value:
                raise ValueError('Historical source member changed: '+name)
        result[name] = {'sha256': value, 'origin': 'verified_archived_bytes',
                        'bundle': str(path), 'bundle_sha256': selected['sha256']}
    return result


def prepare(parent, archive, regression, out):
    old = json.loads((parent/'manifest.json').read_text())
    binding = bind_historical_sources(old['source']['files'], archive)
    # verify_gate's source context is historical here, after every historical
    # byte is independently accounted for above. Its raw/effect/ledger/replay
    # checks execute unchanged; this never labels old trajectories as current.
    original_context = base.source_manifest
    try:
        base.source_manifest = lambda: old['source']
        historical, hashes = base.verify_gate(parent)
    finally:
        base.source_manifest = original_context
    short = ROOT/'outputs/factory_calibration_rhs_production_20261023'
    diagnostic = json.loads((short/'manifest.json').read_text())
    readback = json.loads((short/'independent_readback.json').read_text())
    if (not readback['passed'] or diagnostic['master_sha256'] != sha(ROOT/'sim/processnet/model_exchange.py')
            or diagnostic['domains_sha256'] != sha(ROOT/'sim/processnet/state_domains.py')):
        raise ValueError('Current short repair evidence is not bound')
    reg = json.loads((regression/'manifest.json').read_text())
    current_source = source_manifest()
    if reg['source']['files'] != current_source['files'] or reg['script_sha256'] != sha(ROOT/'setup/qualify_factory_domain_guard.py'):
        raise ValueError('Full-regression runtime identity changed')
    m = deepcopy(historical)
    m['version'] = 5
    m['testbed']['cache_directory'] = str(out/'bank')
    m['source'] = current_source
    m['backend_id'] = FactoryAdapter(m['testbed']).describe()['backend_id']
    if m['backend_id'] != reg['backend_id']:
        raise ValueError('Regression and physical-control backends differ')
    m['amendment'] = {'id': 'v5-pre-evaluation-trial-domain', 'parent': str(parent),
                      'historical_gate_hashes': hashes,
                      'historical_source_binding_sha256': digest(binding),
                      'rationale': 'Guard illegal numerical property trials before FMU evaluation; unchanged FMU, physical/controller/action/metric protocol'}
    m['domain_repair'] = {'regression_directory': str(regression),
                          'regression_manifest_sha256': sha(regression/'manifest.json'),
                          'regression_pending_at_preparation': not (regression/'domain_regression_gate.json').exists(),
                          'short_diagnostic_directory': str(short),
                          'short_readback_sha256': sha(short/'independent_readback.json'),
                          'protocol_sha256': sha(ROOT/'docs/scenarios/FACTORY_CVODE_TRIAL_DOMAIN_V5.md'),
                          'admission': 'Full four-case regression must pass before study preparation/training; controls may execute independently in parallel'}
    m['preparer_sha256'] = sha(__file__)
    m['scope'] = 'Current runtime physical-control qualification; all prior failures retained, separate full-regression and replay gates still required'
    out.mkdir(parents=True, exist_ok=False)
    write_json(out/'historical_source_binding.json', binding)
    write_json(out/'manifest.json', m)
    (out/'manifest.sha256').write_text(digest(m))
    (out/'preparer_source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({'prepared': str(out), 'backend_id': m['backend_id'],
                      'controls': len(m['controls']), 'seeds': m['seeds'],
                      'regression_still_required': True}), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parent', type=Path, required=True)
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--regression', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    prepare(a.parent.resolve(), a.archive.resolve(), a.regression.resolve(), a.output.resolve())
