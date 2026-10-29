"""Freeze terminal startup-cut runtimes from the isolated build tree, losslessly.

No process is stopped and no original is removed. Each receipt must be terminal;
the currently running whole-graph candidate is outside this explicit cut scope.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True);a=p.parse_args()
    base=a.base.resolve()
    if not base.is_relative_to(ROOT/'outputs') or not base.is_dir():raise ValueError('Existing project output scope required')
    receipts=sorted(base.glob('*_bounded_receipt.json'))
    if not receipts:raise ValueError('No terminal owned cuts')
    frozen=[]
    for receipt in receipts:
        owner=json.loads(receipt.read_text())
        if owner['status'] not in ['terminal','wall_budget_exhausted']:raise ValueError('Live or unknown owner: '+receipt.name)
        name=receipt.name.removesuffix('_bounded_receipt.json');build=base/name
        if not build.is_dir():raise ValueError('Missing frozen producer folder')
        # Exact-binary controls already contain their binary/setup/result and bind
        # the base executable by digest. Do not invent another Linux build path.
        runtime=Path('/opt/cps-modelica/build')/name
        record={'receipt_sha256':sha(receipt),'linux_runtime':str(runtime),'files':[]}
        if runtime.is_dir():
            for source in sorted(runtime.iterdir()):
                if not source.is_file() or source.is_symlink():continue
                if source.suffix not in ['.c','.h','.xml','.json','.log','.csv'] and not source.name.startswith('CPSWet'):continue
                if source.suffix in ['.o','.a','.makefile','.libs','.bin']:continue
                target=build/'retained_runtime'/source.name
                target.parent.mkdir(parents=True,exist_ok=True)
                digest=sha(source);compressed=source.suffix=='.csv'
                if compressed:target=target.with_suffix(target.suffix+'.gz')
                if target.exists():
                    with (gzip.open(target,'rb') if compressed else target.open('rb')) as incoming:
                        if hashlib.file_digest(incoming,'sha256').hexdigest()!=digest:raise ValueError('Preserve prior differing snapshot: '+str(target))
                else:
                    with source.open('rb') as incoming,(gzip.open(target,'xb') if compressed else target.open('xb')) as outgoing:
                        shutil.copyfileobj(incoming,outgoing,length=8*1024**2)
                with (gzip.open(target,'rb') if compressed else target.open('rb')) as incoming:
                    if hashlib.file_digest(incoming,'sha256').hexdigest()!=digest or sha(source)!=digest:raise ValueError('Runtime changed while preserving')
                record['files'].append({'source':source.name,'raw_sha256':digest,'raw_bytes':source.stat().st_size,
                    'path':str(target.relative_to(base)),'stored_sha256':sha(target),'stored_bytes':target.stat().st_size})
        record['linux_runtime_present']=runtime.is_dir()
        destination=build/'terminal_runtime_preservation.json'
        encoded=json.dumps(record,indent=2)+'\n'
        if destination.exists() and json.loads(destination.read_text())!=record:raise ValueError('Preserve conflicting prior runtime manifest')
        destination.write_text(encoded);frozen.append({'name':name,'receipt_sha256':record['receipt_sha256'],'files':len(record['files'])})
        print(json.dumps(frozen[-1]),flush=True)
    inventory=base/'terminal_runtime_inventory_v1.json'
    data={'scope':'terminal startup diagnostic cuts only; no whole-factory qualification','cuts':frozen}
    if inventory.exists() and json.loads(inventory.read_text())!=data:raise ValueError('Preserve prior inventory')
    inventory.write_text(json.dumps(data,indent=2)+'\n')


if __name__=='__main__':main()
