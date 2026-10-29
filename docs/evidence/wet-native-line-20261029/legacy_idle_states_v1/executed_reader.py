"""Read actual compiled mover state choices; this does not qualify a trajectory."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('case');p.add_argument('--output',type=Path,required=True)
    p.add_argument('--pump',action='append');a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_]+',a.case):raise ValueError('Simple owned build name required')
    xmls=list((Path('/opt/cps-modelica/build')/a.case).glob('*_init.xml'))
    if len(xmls)!=1:raise ValueError('One completed compiler metadata file required')
    data=xmls[0].read_bytes();t=ET.fromstring(data);states=[v.attrib['name'] for v in t.find('ModelVariables') if v.attrib.get('classType')=='rSta']
    pumps=a.pump or ['water.pump','stock.pump','A.recirculation','B.recirculation'];selected={}
    for pump in pumps:
        prefix=pump+'.mover.vol.dynBal.'
        selected[pump]=[n for n in states if n.startswith(prefix)]
    result={'scope':'compiled-state metadata only; no physical/dynamic/whole-factory qualification',
        'case':a.case,'xml_sha256':hashlib.sha256(data).hexdigest(),'selected_state_count':len(states),
        'actual_pump_states':selected,'all_requested_pt_states_selected':all(
            all(pump+'.mover.vol.dynBal.medium.'+n in selected[pump] for n in ['p','T'])
            and all(pump+'.mover.vol.dynBal.'+n not in selected[pump] for n in ['m','U']) for pump in pumps),
        'xml_unchanged':data==xmls[0].read_bytes(),'whole_testbed_qualified':False}
    out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped output required')
    out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    (out/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
