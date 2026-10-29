"""Freeze the already-used source/ABI dependencies for this closed checkpoint."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    base=ROOT/'outputs/wet_native_io_20261029';out=base/'dependencies'
    if out.exists():raise ValueError('Preserve prior dependency capture')
    out.mkdir();members=[]
    bridge=json.loads((base/'input_bridge_build_v3/manifest.json').read_text())
    files={**bridge['abi_dependencies'],bridge['upstream_path']:bridge['upstream_sha256']}
    for name,expected in files.items():
        source=Path(name);target=out/'filesystem'/source.relative_to('/')
        if sha(source)!=expected:raise ValueError('Dependency changed since adapter build')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        if sha(target)!=expected or sha(source)!=expected:raise ValueError('Copied dependency differs')
        members.append({'original_path':name,'path':target.relative_to(base).as_posix(),'sha256':expected,'bytes':target.stat().st_size})
    for name,model in [('native_water_tight_v1','CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated'),
                       ('source_stock_pt_v1','CPSWetDiagnostics.SourceStockBuildingsPTEquilibrated')]:
        source=Path('/opt/cps-modelica/build')/name/(model+'_init.xml');target=out/(name+'_init.xml')
        expected=sha(source);shutil.copyfile(source,target)
        if sha(target)!=expected:raise ValueError('Original setup copy differs')
        members.append({'original_path':str(source),'path':target.relative_to(base).as_posix(),'sha256':expected,'bytes':target.stat().st_size})
    upstream=[]
    for path in sorted((base/'upstream_1_27_1').glob('*.fetch.json')):
        fetched=json.loads(path.read_text());target=path.with_name(path.name.removesuffix('.fetch.json'))
        # Preserve the exact UTF-8 text returned by the connector, avoiding
        # Windows checkout newline conversion in these raw output snapshots.
        target.write_bytes(fetched['content'].encode('utf-8'))
        upstream.append({'url':fetched['url'],'version':fetched['version'],'path':target.relative_to(base).as_posix(),'sha256':sha(target),'bytes':target.stat().st_size})
    record={'scope':'Exact used native ABI/libraries, original source setups and versioned upstream text',
        'members':members,'upstream_sources':upstream,'all_bytes_verified':True,'whole_testbed_qualified':False}
    (out/'manifest.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'dependencies':len(members),'upstream_sources':len(upstream),'bytes':sum(p['bytes'] for p in members)}))


if __name__=='__main__':main()
