"""Install the already downloaded official MSL archive into a fresh runtime folder."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('destination',type=Path);a=p.parse_args()
destination=a.destination.resolve();destination.mkdir(parents=True,exist_ok=False)
with zipfile.ZipFile(a.archive) as archive:
    for name in archive.namelist():
        if not (destination/name).resolve().is_relative_to(destination):raise ValueError('Unsafe archive member')
    archive.extractall(destination)
print(json.dumps({'archive_sha256':hashlib.sha256(a.archive.read_bytes()).hexdigest(),'destination':str(destination),'packages':[str(f) for f in destination.glob('*/package.mo')]}))
