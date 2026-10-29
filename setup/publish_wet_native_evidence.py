"""Publish byte-verified source transport and failed numerical-control evidence."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    out=ROOT/'docs/evidence/wet-native-transport-20261029'
    if out.exists():raise ValueError('Preserve prior portable evidence')
    out.mkdir(parents=True,exist_ok=False);members=[]
    def copy(source,relative):
        target=out/relative;target.parent.mkdir(parents=True,exist_ok=True);digest=sha(source)
        shutil.copyfile(source,target)
        if sha(source)!=digest or sha(target)!=digest:raise ValueError('Publication bytes differ')
        members.append({'path':target.relative_to(out).as_posix(),'sha256':digest,'bytes':target.stat().st_size})
    counts={}
    for kind,folder in [('internal','wet_internal_steps_20261029'),('native','wet_native_opcua_20261029')]:
        base=ROOT/'outputs'/folder;receipts=sorted(base.glob('*_bounded_receipt.json'));counts[kind]=len(receipts)
        for receipt in receipts:
            if json.loads(receipt.read_text())['status'] not in ('terminal','wall_budget_exhausted'):raise ValueError('Live evidence cannot be published')
            name=receipt.name.removesuffix('_bounded_receipt.json');case=base/name
            copy(receipt,Path(kind)/name/'ownership.json')
            for item in ['plan.json','manifest.json','result.json','initial_metadata.json','source_res.csv','internal_requests.jsonl',
                    'internal_progress.json','progress.json','radau_trial_diagnostic.json','snapshots.jsonl','nodes.json','executed_probe.py','executed_native_clock.py']:
                if (case/item).is_file():copy(case/item,Path(kind)/name/item)
            for source in sorted((case/'source').rglob('*.py')):
                copy(source,Path(kind)/name/'executed_sources'/source.relative_to(case/'source'))
        for case in sorted(base.iterdir()):
            if not case.is_dir() or not any(s in case.name for s in ['audit','analysis','verification']):continue
            for source in sorted(case.rglob('*')):
                if source.is_file() and source.suffix!='.pyc':copy(source,Path(kind)/case.name/source.relative_to(case))
    if counts!={'internal':5,'native':3}:raise ValueError('Expected five numerical and three native producers')
    dependency=ROOT/'outputs/wet_native_opcua_20261029/dependencies'
    for item in ['client_environment.json','installed_requirements.txt']:
        copy(dependency/item,Path('dependencies')/item)
    index={'scope':'Eight closed producers. Fixed timed water-source native transport admitted only; no factory or plant-actuation qualification',
        'whole_testbed_qualified':False,'producer_counts':counts,'native_source_admissions':1,'fmi_source_admissions':0,
        'members':members,'all_source_and_published_bytes_verified':True}
    (out/'manifest.json').write_text(json.dumps(index,indent=2)+'\n')
    print(json.dumps({'members':len(members),'bytes':sum(m['bytes'] for m in members),'producer_counts':counts}))


if __name__=='__main__':main()
