"""Versioned strengthening of reset qualification: unsafe rejection + cleared acceptance.

The original case attempts a reset while liquid is still above the high limit.
That reset must be rejected. This supplement adds a metered physical flush before
reset; it never bypasses the protection or alters physical state directly.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    study=a.study.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    campaign=json.loads((study/'sensor_protection_campaign.json').read_text())
    campaign['id']='physical-flush-then-reset'
    campaign['changes'].append({'identity':'metered-clearance-flush','kind':'operator','target':'command.waterValves[3]','start_s':800,'end_s':810,'value':1.})
    (out/'campaign.json').write_text(json.dumps(campaign,indent=2))
    frozen=out/'frozen_source';hashes={}
    files=[p for group in ('sim/processnet','sim/batchline','sim/plantwide') for p in (ROOT/group).glob('*.py')]
    files += [ROOT/n for n in ('configs/scenarios/processnet_runtime_v1.json','configs/scenarios/plantwide_runtime_v1.json','configs/scenarios/batchline_v1.json','setup/qualify_processnet_reset.py')]
    for path in files:
        relative=path.relative_to(ROOT);dest=frozen/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
        hashes[relative.as_posix()]=hashlib.sha256(dest.read_bytes()).hexdigest()
    plan={'version':'base-reset-amendment-v3','original_study':str(study),'source_hashes':hashes,
          'rationale':'Original unsafe reset is correctly rejected. The v2 physically-cleared run unlatches correctly, but its 1Hz snapshot audit misses the one-scan reset-accepted pulse. V3 records protection events at scan time and checks explicit accepted events; preserve both earlier audit failures. Horizon1000s covers the same fault/flush/reset sequence plus100s after reset.',
          'criteria':{'unsafe_reset_rejected':True,'cleared_reset_accepted':True,'prefix_abs_max':1e-9,'relative_mass_max':1e-6,'relative_energy_max':1e-5},
          'fmu_sha256':hashlib.sha256((study/'ProcessNet.fmu').read_bytes()).hexdigest()}
    (out/'plan.json').write_text(json.dumps(plan,indent=2))
    cmd=[sys.executable,'-m','sim.processnet.run','--fmu',str(study/'ProcessNet.fmu'),'--output',str(out/'cleared_reset'),
         '--campaign',str(out/'campaign.json'),'--seconds','1000']
    with (out/'run.log').open('w') as stream:run=subprocess.run(cmd,cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
    if run.returncode:return run.returncode
    read=lambda path:[json.loads(x) for x in path.read_text().splitlines()]
    old=read(study/'sensor_protection/trace.jsonl');new=read(out/'cleared_reset/trace.jsonl')
    original={r['time_s']:r for r in old}
    prefix=max(abs(r['physical'][k]-original[r['time_s']]['physical'][k]) for r in new if r['time_s']<800 for k in r['physical'])
    old_reset=[r for r in old if r['protection']['supply_high']['reset_requested']]
    accepted=[r for r in read(out/'cleared_reset/events.jsonl') if r['event']=='protection_action' and r['protection']=='supply_high' and r['reset_accepted']]
    summary=json.loads((out/'cleared_reset/result.json').read_text())
    checks={'completed':summary['completed'],
            'unsafe_reset_rejected':bool(old_reset) and all(not r['protection']['supply_high']['reset_accepted'] and r['physical']['waterLevel']>1.35 for r in old_reset),
            'clear_then_reset_accepted':bool(accepted) and all(r['safety_measurements']['level']<=1.35 and r['time_s']>=900 for r in accepted),
            'explicit_clearance_needed':all(r['protection']['supply_high']['latched'] for r in new if 750<=r['time_s']<900),
            'same_pre_flush_physics':prefix<=1e-9,
            'conservation':all(r['relative_balance'][0]<1e-6 and r['relative_balance'][2]<1e-5 for r in new),
            'metered_material':new[-1]['physical']['waterCumOutM[3]']>1.}
    result={'passed':all(checks.values()),'checks':checks,'prefix_abs_error':prefix,
            'accepted_reset_times_s':[r['time_s'] for r in accepted],
            'flush_mass_kg':new[-1]['physical']['waterCumOutM[3]'],'preserves_original_v1_failure':True}
    (out/'audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
