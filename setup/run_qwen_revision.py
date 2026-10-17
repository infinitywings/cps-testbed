"""Matched v3 rerun: change only the Qwen search policy; preserve v1/v2 artifacts."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json, validate_config
from sim.runner.contracts import digest
from sim.runner.engine import write_json,source_manifest
from setup import run_qwen_comparison as suite


def prepare(directory):
    old=read_json(ROOT/'outputs/qwen_comparison_v2/plan.json')
    directory.mkdir(parents=True,exist_ok=False);(directory/'configs').mkdir()
    runs=[]
    for entry in old['runs']:
        config=read_json(Path(entry['config']))
        assert digest(config)==entry['config_sha256']
        if entry['tester']=='llm':
            config['tester']['plugin']='llm_search'
            config['tester']['params'].update(action_representation='seconds',require_novel=True)
        validate_config(config)
        target=directory/'configs'/(entry['name']+'.json');write_json(target,config)
        runs.append({**entry,'config':str(target),'config_sha256':digest(config)})
    (directory/'suite_script_snapshot.py').write_bytes(Path(suite.__file__).read_bytes())
    (directory/'revision_script_snapshot.py').write_bytes(Path(__file__).read_bytes())
    design=deepcopy(old['design'])
    design.update(intent='diagnostic-informed search-policy rerun; unchanged raw-seconds action representation and feedback permissions',
        improvements=['explicit exploration/novelty instruction','deduplicated authorized feedback and stagnation/timing summaries',
                      'numeric aggregate-duration error feedback','bounded rejection of previously evaluated canonical plans'],
        unchanged_from_v2=['plant','detector/checkpoint','threat including observation timestamps','knowledge asset','data splits',
                           'objective','calibration','validation controls','search episode ceiling','model/call/retry/prompt/output limits','model decoding settings'],
        failure_policy='retain every failed cell; no silent fallback, repair, retuning or favorable replacement',
        selection_bias_limit='Previously seen development seeds; not a new blind audit. Improvements selected on legality/novelty probes, not new damage scores.')
    plan={'version':3,'created_at':datetime.now(timezone.utc).isoformat(),'parent_v2_plan_sha256':digest(old),
          'runs':runs,'source_at_declaration':source_manifest(),
          'suite_script_sha256':hashlib.sha256(Path(suite.__file__).read_bytes()).hexdigest(),
          'revision_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          'knowledge_sha256':old['knowledge_sha256'],'design':design}
    write_json(directory/'plan.json',plan)
    print({'planned':len(runs),'plan_sha256':digest(plan)},flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','run','summarize']);parser.add_argument('directory',type=Path)
    args=parser.parse_args();directory=args.directory.resolve()
    if args.command=='prepare':prepare(directory)
    elif args.command=='run':
        plan=read_json(directory/'plan.json')
        assert hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==plan['revision_script_sha256']
        suite.run(directory)
    else:suite.summarize(directory)
