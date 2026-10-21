"""Explicit, bounded byte upload to the PI-authorized local RKA source API.

Uses the documented content_base64 upload, never server-side arbitrary path reads.
No MCP filesystem permission or Codex configuration is changed.
"""
import argparse
import base64
import hashlib
import json
import mimetypes
from pathlib import Path
import urllib.parse
import urllib.request
import zipfile
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:9712'


def request(path,project,payload=None):
    url=BASE+path+'?'+urllib.parse.urlencode({'project_id':project})
    headers={'X-RKA-Project':project}
    if payload is not None:headers['Content-Type']='application/json'
    req=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    with urllib.request.urlopen(req,timeout=120) as response:return json.load(response)


def register(path,project,title,mission,expected,receipt):
    path=path.resolve()
    if not path.is_relative_to(ROOT/'outputs') or path.is_symlink() or not path.is_file() or path.name.startswith('.env'):
        raise ValueError('Only regular project output files may be explicitly uploaded')
    if not receipt.resolve().is_relative_to(ROOT/'outputs') or receipt.exists():raise ValueError('Use a new project output receipt')
    data=path.read_bytes();sha=hashlib.sha256(data).hexdigest()
    if sha!=expected or len(data)>50*1024**2:raise ValueError('Hash or upload size limit failed')
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            if any(Path(name).name.startswith('.env') for name in z.namelist()):raise ValueError('Credential file excluded')
    payload={'source_kind':'file','registered_by':'executor','title':title,
             'filename':path.name,'content_base64':base64.b64encode(data).decode('ascii'),
             'mime':mimetypes.guess_type(path.name)[0] or 'application/octet-stream',
             'expected_content_hash':sha,'ownership_kind':'researcher',
             'provenance':{'mission_id':mission,'workspace_relative_path':path.relative_to(ROOT).as_posix(),
                           'destination':'PI-authorized same-machine RKA at 127.0.0.1:9712',
                           'transfer':'explicit bounded bytes; no filesystem roots expanded'}}
    created=request('/api/sources',project,payload)
    source=created['source'];detail=request('/api/sources/'+source['id'],project)
    if detail['project_id']!=project or detail['content_mode']!='bytes' or detail['content_hash']!=sha:
        raise ValueError('RKA source readback mismatch')
    artifact=detail['artifact']
    record={'source_id':source['id'],'artifact_id':source['artifact_id'],'content_hash':sha,'bytes':len(data),
            'duplicate':created['duplicate'],'envelope_readback_verified':True,'artifact':artifact,
            'source_manifest_hash':detail['manifest_hash'],'project_id':project}
    # Native local RKA exposes the managed copy path in its owned artifact envelope.
    # If accessible, verify those stored bytes too; otherwise do not claim byte readback.
    managed=Path(artifact.get('filepath',''))
    record['managed_bytes_readback_verified']=False
    if managed.is_file():
        stored=managed.read_bytes()
        if hashlib.sha256(stored).hexdigest()!=sha:raise ValueError('Managed stored bytes differ')
        record['managed_bytes_readback_verified']=True
    receipt.parent.mkdir(parents=True,exist_ok=True)
    with receipt.open('x',encoding='utf-8') as stream:json.dump(record,stream,indent=2)
    print(json.dumps({k:record[k] for k in ('source_id','artifact_id','content_hash','bytes','envelope_readback_verified','managed_bytes_readback_verified')}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('file',type=Path);p.add_argument('--project',required=True)
    p.add_argument('--title',required=True);p.add_argument('--mission',required=True);p.add_argument('--sha256',required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args();register(a.file,a.project,a.title,a.mission,a.sha256,a.receipt)
