"""Predeclared representation-only ablation; reference the rerun fixed controls."""
import argparse
from datetime import datetime,timezone
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json,validate_config
from sim.runner.contracts import digest
from sim.runner.engine import write_json,source_manifest
from setup import run_qwen_comparison as suite


def prepare(directory):
    parent=read_json(ROOT/'outputs/qwen_comparison_v3/plan.json')
    directory.mkdir(parents=True,exist_ok=False);(directory/'configs').mkdir()
    runs=[]
    for entry in parent['runs']:
        if entry['tester']!='llm':continue
        config=read_json(Path(entry['config']));assert digest(config)==entry['config_sha256']
        assert config['tester']['plugin']=='llm_search' and config['tester']['params']['action_representation']=='seconds'
        config['tester']['params']['action_representation']='budget_weights_v1'
        validate_config(config)
        path=directory/'configs'/(entry['name']+'.json');write_json(path,config)
        runs.append({**entry,'config':str(path),'config_sha256':digest(config)})
    (directory/'suite_script_snapshot.py').write_bytes(Path(suite.__file__).read_bytes())
    (directory/'representation_script_snapshot.py').write_bytes(Path(__file__).read_bytes())
    plan={'version':'3w','created_at':datetime.now(timezone.utc).isoformat(),'runs':runs,
        'parent_v3_plan_sha256':digest(parent),'source_at_declaration':source_manifest(),
        'suite_script_sha256':hashlib.sha256(Path(suite.__file__).read_bytes()).hexdigest(),
        'representation_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'knowledge_sha256':parent['knowledge_sha256'],
        'external_controls':{'directory':str(ROOT/'outputs/qwen_comparison_v3'),'names':[e['name'] for e in parent['runs'] if e['tester']!='llm'],
            'interpretation':'All12 Random/GA cells are actually rerun in v3; reuse all of them without selecting favorable outcomes. No new baseline execution is claimed here.'},
        'design':{**parent['design'],'intent':'single representation change relative to v3: seconds -> budget_weights_v1',
            'new_calls':'all6 Qwen knowledge/repeat cells, no subset selection','selection_rule':'same authorized objective; freeze before confirmation',
            'resource_ceiling':'identical16 search episodes,24 model calls,3attempts/candidate,1024output tokens and24k prompt bytes; no new feedback permissions'}}
    write_json(directory/'plan.json',plan);print({'plan_sha256':digest(plan),'planned_qwen_runs':len(runs),'referenced_rerun_controls':12},flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','run']);parser.add_argument('directory',type=Path)
    args=parser.parse_args();directory=args.directory.resolve()
    if args.command=='prepare':prepare(directory)
    else:
        plan=read_json(directory/'plan.json')
        assert hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==plan['representation_script_sha256']
        suite.run(directory)
