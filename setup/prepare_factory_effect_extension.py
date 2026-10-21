"""Declare a 9000 s follow-on only after the original gate has finished.

Preserves controls, floors, sources, action budget and seeds. Requires independent
onset-batch delivery coverage at study admission; never alters the parent run.
"""
import argparse
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json
from sim.runner.contracts import digest
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.engine import write_json,source_manifest
from setup.run_factory_effect_gate import load
from setup.audit_factory_effect_gate import audit


def prepare(parent,out):
    m,_=load(parent)
    terminal=read_json(parent/'effect_gate.json')
    # Reject partial, corrupt or differently failed runs rather than assuming a
    # longer horizon fixes unrelated execution or physical failures.
    if terminal['passed'] or terminal['checks'].get('shared_cooling') is not False:
        raise ValueError('Expected retained failed shared-cooling delivery control')
    if any(not passed for key,passed in terminal['checks'].items() if key!='shared_cooling'):
        raise ValueError('Additional gate failures require separate diagnosis before extension')
    if not audit(parent)['passed']:raise ValueError('Parent independent record audit failed')
    if m['testbed']['episode_seconds']!=6000:raise ValueError('This amendment applies only to the 6000 s parent')
    if [r['case'] for r in terminal['results']]!=m['controls']:raise ValueError('Incomplete parent cases')
    next_manifest=deepcopy(m)
    next_manifest['source']=source_manifest()
    next_manifest['testbed'].update(episode_seconds=9000,cache_directory=str(out/'bank'))
    next_manifest['backend_id']=FactoryAdapter(next_manifest['testbed']).describe()['backend_id']
    next_manifest['amendment']={
        'id':'v2b-end-to-end-observation-9000s',
        'parent':str(parent),'parent_manifest_sha256':hashlib.sha256((parent/'manifest.json').read_bytes()).hexdigest(),
        'parent_gate_sha256':hashlib.sha256((parent/'effect_gate.json').read_bytes()).hexdigest(),
        'changed':['episode_seconds','cache_directory','backend_id','onset_batch_coverage'],
        'rationale':'6000 s clean references ship no material from either reactor batch present at onset. Extend the observation tail to include downstream transport and batch delivery; retain failed controls and unchanged effect endpoints.',
        'no_physical_or_action_change':True}
    next_manifest['batch_coverage']={'onset_s':m['testbed']['warmup_seconds'],
        'minimum_delivered_kg_per_line':1.,'minimum_tail_after_first_delivery_s':60,
        'scope':'Clean references only. Intervened batch non-delivery remains an effect/censored outcome, not an exclusion.',
        'script_sha256':hashlib.sha256((ROOT/'setup/factory_batch_coverage.py').read_bytes()).hexdigest()}
    next_manifest['preparer_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'manifest.json',next_manifest)
    (out/'manifest.sha256').write_text(digest(next_manifest))
    print('Prepared new 9000 s development version: '+str(out))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parent',type=Path);p.add_argument('directory',type=Path)
    a=p.parse_args();prepare(a.parent.resolve(),a.directory.resolve())
