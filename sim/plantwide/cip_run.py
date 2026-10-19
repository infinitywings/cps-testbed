"""Fresh CIP-stage run with source snapshots and separately recorded physical inventory."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import platform
import numpy as np
from .cip import CIPPlant
from .plant import ROOT
from .run import save


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--hours",type=float,default=2)
    parser.add_argument("--seed",type=int,default=200)
    parser.add_argument("--case",choices=["nominal","heat_half","cip_heat_off","short_clean","waste_closed","water_low"],default="nominal")
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    overrides={"heater_limit_w":750.0} if args.case=="heat_half" else {"heater_limit_w":0.0} if args.case=="cip_heat_off" else {"circulation_s":0.0,"rinse_s":0.0} if args.case=="short_clean" else {}
    options={"waste_closed":[[0,args.hours*3600]]} if args.case=="waste_closed" else {}
    plant=CIPPlant(args.seed,cip_overrides=overrides,cip_options=options,overrides={"water":{"header_capacity_kg_s":.05}} if args.case=="water_low" else None)
    files=list((ROOT/'sim/plantwide').glob('*.py'))+list((ROOT/'sim/batchline').glob('*.py'))+[ROOT/'configs/scenarios'/n for n in ('batchline_v1.json','plantwide_runtime_v1.json','plantwide_cip_v1.json')]
    manifest={"case":args.case,"seed":args.seed,"hours":args.hours,"resolved_config":plant.spec,"resolved_cip":plant.cip.spec,"resolved_options":plant.options,"cip_options":options,"source_hashes":{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    manifest["runtime"]={"python":platform.python_version(),"numpy":np.__version__,"platform":platform.platform()}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    for file in files:
        target=out/'source'/file.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(file.read_bytes())
    start=time.monotonic()
    try:
        plant.run(args.hours*3600);save(plant,out)
    except Exception as exc:
        (out/'failure.json').write_text(json.dumps({"error":repr(exc),"time_s":plant.time}));raise
    print(json.dumps({**plant.summary(),"wall_seconds":time.monotonic()-start},indent=2))


if __name__=='__main__':main()
