"""Register bounded local evidence archives through the native RKA MCP transport."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PROJECT='prj_01M5315F5HGSWTYBAS18P17E7C'


async def register(folder,mission):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    import httpx
    manifest=json.loads((folder/'manifest.json').read_text())
    receipts=folder/'rka_receipts.json';saved=json.loads(receipts.read_text()) if receipts.exists() else {}
    env=os.environ.copy();env.update(RKA_API_URL='http://127.0.0.1:9712',RKA_HOST_FILE_ROOTS=json.dumps([str(ROOT)]),PYTHONIOENCODING='utf-8')
    server=StdioServerParameters(command='C:/Users/missi/Code/rka-runtime/bin/rka.exe',args=['mcp'],env=env,cwd=str(ROOT))
    with (folder/'rka.stderr.log').open('a',encoding='utf-8') as error_log:
        async with stdio_client(server,errlog=error_log) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                for bundle in manifest['bundles']:
                    path=ROOT/bundle['path'];digest=hashlib.sha256(path.read_bytes()).hexdigest()
                    if digest!=bundle['sha256']:raise RuntimeError('Archive changed')
                    if bundle['path'] not in saved:
                        response=await session.call_tool('rka_execute',{'args':{
                            'operation':'register_source','project_id':PROJECT,'source_kind':'file','filepath':str(path),
                            'title':'OpenModelica process implementation/evidence: '+path.stem,'registered_by':'executor',
                            'ownership_kind':'unknown','ownership_note':'Project implementation/evidence with compiled open-source Modelica/FMPy dependencies where included.',
                            'expected_content_hash':digest,'provenance':{'commit':manifest['commit'],'mission_id':mission,'scope':manifest['scope']}}})
                        if response.isError:raise RuntimeError(response)
                        value=(response.structuredContent or {}).get('result') or '\n'.join(getattr(c,'text','') for c in response.content)
                        saved[bundle['path']]=json.loads(value);receipts.write_text(json.dumps(saved,indent=2))
                    if saved[bundle['path']]['source']['content_hash']!=digest:raise RuntimeError('Stored hash mismatch')
    with httpx.Client(base_url='http://127.0.0.1:9712',headers={'X-RKA-Project':PROJECT},timeout=30) as client:
        for name,value in saved.items():
            response=client.get('/api/sources/'+value['source']['id']);response.raise_for_status()
            record=response.json();record=record.get('source',record)
            if record['content_hash']!=value['source']['content_hash']:raise RuntimeError('Readback mismatch')
    result={'registered_and_readback_verified':len(saved),'commit':manifest['commit'],
            'source_ids':{name:value['source']['id'] for name,value in saved.items()}}
    (folder/'rka_verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--mission',required=True);a=p.parse_args();asyncio.run(register(a.archive.resolve(),a.mission))
