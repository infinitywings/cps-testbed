"""Fetch the official public OCI image and flatten it for an isolated WSL import.

No Docker daemon or filesystem extraction of untrusted archive paths is used.
Layer bytes and registry manifests are verified and retained for provenance.
"""
from pathlib import Path, PurePosixPath
from urllib.request import Request, urlopen
import argparse
import copy
import hashlib
import json
import ssl
import tarfile

REPOSITORY='openmodelica/openmodelica'
TAG='v1.27.1-minimal'
REGISTRY='https://registry-1.docker.io/v2/'+REPOSITORY


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--ca-file',type=Path);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    context=ssl.create_default_context(cafile=str(args.ca_file) if args.ca_file else None)
    token=json.load(urlopen('https://auth.docker.io/token?service=registry.docker.io&scope=repository:'+REPOSITORY+':pull',context=context,timeout=30))['token']
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'}
    def request(path):return urlopen(Request(REGISTRY+path,headers=headers),context=context,timeout=60)
    index_bytes=request('/manifests/'+TAG).read();index=json.loads(index_bytes)
    (out/'index.json').write_bytes(index_bytes)
    if 'manifests' in index:
        descriptor=next(m for m in index['manifests'] if m.get('platform',{}).get('os')=='linux' and m['platform'].get('architecture')=='amd64')
        digest=descriptor['digest'];manifest_bytes=request('/manifests/'+digest).read()
        assert 'sha256:'+hashlib.sha256(manifest_bytes).hexdigest()==digest
    else:
        manifest_bytes=index_bytes;digest='sha256:'+hashlib.sha256(manifest_bytes).hexdigest()
    manifest=json.loads(manifest_bytes);(out/'manifest.json').write_bytes(manifest_bytes)
    assert digest=='sha256:1fa776fd2f03cdcfc03db6f6ac69888dd48c8eca442034495b178dc73b96dc40','Publisher digest differs from pinned release'
    config_bytes=request('/blobs/'+manifest['config']['digest']).read()
    assert 'sha256:'+hashlib.sha256(config_bytes).hexdigest()==manifest['config']['digest']
    (out/'image_config.json').write_bytes(config_bytes)
    layers=[]
    for i,layer in enumerate(manifest['layers']):
        target=out/f'layer-{i:02d}.tar.gz';h=hashlib.sha256();size=0
        with request('/blobs/'+layer['digest']) as source,target.open('xb') as dest:
            while data:=source.read(1024*1024):dest.write(data);h.update(data);size+=len(data)
        assert 'sha256:'+h.hexdigest()==layer['digest'] and size==layer['size']
        layers.append(target);print(json.dumps({'layer':i+1,'of':len(manifest['layers']),'verified_bytes':size}),flush=True)
    # Index only archive names and layer/member positions; never materialize them
    # onto the host filesystem. OCI whiteouts remove lower-layer entries.
    winners={}
    for layer_index,path in enumerate(layers):
        with tarfile.open(path,'r|gz') as archive:
            for member_index,member in enumerate(archive):
                name=str(PurePosixPath(member.name))
                if name in ('.',''):continue
                if name.startswith('/') or '..' in PurePosixPath(name).parts:raise ValueError('Unsafe archive path')
                part=PurePosixPath(name);base=part.name;parent=str(part.parent)
                if base.startswith('.wh.'):
                    if base=='.wh..wh..opq':
                        prefix='' if parent=='.' else parent+'/'
                        winners={n:v for n,v in winners.items() if not(n.startswith(prefix) and v[0]<layer_index)}
                    else:
                        removed=str(part.parent/base[4:]);winners={n:v for n,v in winners.items() if n!=removed and not n.startswith(removed+'/')}
                    continue
                winners[name]=(layer_index,member_index)
    rootfs=out/'rootfs.tar'
    with tarfile.open(rootfs,'w',format=tarfile.PAX_FORMAT) as combined:
        for layer_index,path in enumerate(layers):
            with tarfile.open(path,'r|gz') as archive:
                for member_index,member in enumerate(archive):
                    name=str(PurePosixPath(member.name))
                    if winners.get(name)!=(layer_index,member_index):continue
                    info=copy.copy(member);info.name=name
                    combined.addfile(info,archive.extractfile(member) if member.isfile() else None)
    h=hashlib.sha256()
    with rootfs.open('rb') as stream:
        while data:=stream.read(1024*1024):h.update(data)
    report={'repository':REPOSITORY,'tag':TAG,'linux_amd64_manifest_digest':digest,'layer_digests':[x['digest'] for x in manifest['layers']],
            'ca_bundle_sha256':hashlib.sha256(args.ca_file.read_bytes()).hexdigest() if args.ca_file else None,
            'rootfs_sha256':h.hexdigest(),'rootfs_bytes':rootfs.stat().st_size,'rootfs_entries':len(winners)}
    (out/'provenance.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))


if __name__=='__main__':main()
