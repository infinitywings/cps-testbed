"""Lossless native evidence archive with explicit source paths and hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--run',type=Path,action='append',required=True)
    parser.add_argument('--include-all-frames',action='store_true')
    args=parser.parse_args(); out=args.output.resolve(); out.mkdir(parents=True,exist_ok=False)
    files=[]
    for run in args.run:
        for path in run.resolve().rglob('*'):
            if not path.is_file() or '__pycache__' in path.parts:continue
            if path.parent.name=='frames' and not args.include_all_frames and path.name not in ('000005.png','000200.png'):continue
            files.append(path)
    files=sorted(set(files))
    records=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    archive=out/'native_evidence.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as stream:
        for path,record in zip(files,records):stream.write(path,record['path'])
        stream.writestr('archive_manifest.json',json.dumps({'files':records,'all_frames':args.include_all_frames},indent=2))
    result={'archive':str(archive),'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
            'files':len(records),'all_frames':args.include_all_frames,
            'scope':'Preserved evidence only; a failed or partial run remains failed or partial.'}
    (out/'archive_receipt.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
