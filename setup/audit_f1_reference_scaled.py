"""F1-RH v2: re-judge the F1 reader's replay-reference verdict with the scale-aware energy limit.

Declared in docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md (F1-RH v2), after the PI decision of 5 December.
The frozen F1 reader (setup/audit_native_line_filling.py) runs first and stays byte-identical. This reader
recomputes only the reference comparison. Every energy channel must satisfy
max_t |live - ref| <= max(5 J, 1e-6 * max_t |ref|). Mass, tracer, pressure, flow and temperature keep their
frozen limits, as do the identical-applied-commands, row-count and reference-hash conditions.
It writes a readback that carries every other frozen verdict field unchanged. The release-hold reader reads it.
"""
import argparse
import hashlib
import json
from pathlib import Path

from setup.audit_native_line_readback import indexed,load
from sim.materialflow.line_channels import thermal_line_spec

FROZEN_LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}
ENERGY_FLOOR_J=5.
ENERGY_RELATIVE=1e-6
HEADS=('A','B')
FROZEN_PASS_FIELDS=('complete','receipts_passed','balances_passed','protection_passed','recipe_outcome_passed','packages_passed','inputs_unchanged')
DECLARATION='docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md#f1-rh-v2-declared-5-december-before-any-v2-data-scale-aware-energy-reference-limit'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def energy_channels(hw,lines):
    heads=[f'line[{i}].fill{L}' for i in lines for L in HEADS]
    return ([x+'.energy' for x in hw['nodes']]+[f'{c}.{f}' for c in ['hot','cold'] for f in ['storedEnergy','sourceHeat','ambientHeat','pumpWork','mechanicalExchange']]
            +[h+'.transferredEnthalpy' for h in heads])


def energy_limit(ref_magnitude):return max(ENERGY_FLOOR_J,ENERGY_RELATIVE*ref_magnitude)


def judge_energy(live,ref,common,channels):
    """Per channel: maximum deviation, reference magnitude, scale-aware limit and verdict."""
    out={}
    for x in channels:
        dev=max(abs(live[t][x]-ref[t][x]) for t in common);mag=max(abs(ref[t][x]) for t in common);lim=energy_limit(mag)
        out[x]={'max_abs_deviation_J':dev,'reference_magnitude_J':mag,'limit_J':lim,'passed':dev<=lim}
    return out


def rejudge(frozen,energy,structural_ok):
    """The v2 verdict: frozen non-energy maxima within their frozen limits, structural conditions, energy per channel."""
    maxima=frozen['reference_maxima']
    others_ok=all(maxima[k]<=v for k,v in FROZEN_LIMITS.items() if k!='energy_J') and maxima['applied_max_abs']==0
    reference_ok=bool(structural_ok and others_ok and all(r['passed'] for r in energy.values()))
    transport_ok=all(frozen['transport'].values())
    filling_ok=bool(reference_ok and transport_ok and all(frozen[k] is True for k in FROZEN_PASS_FIELDS)
                    and (frozen.get('purges_passed',True) is True))
    return reference_ok,others_ok,filling_ok


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--readback',type=Path,required=True,help='readback.json of the frozen F1 reader on the same case and reference')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    frozen=json.loads(a.readback.read_text())
    plan=json.loads((a.case/'plan.json').read_text());lines=range(1,plan['n_lines']+1)
    _,hw=thermal_line_spec(plan['n_lines'],cip=True,filling=True,steady_local=plan.get('steady_local',False))
    live=indexed(load(a.case/'line_res.csv'))
    manifest=json.loads((a.reference/'manifest.json').read_text());refpath=a.reference/manifest['artifact']
    ref=indexed([{(k.removeprefix('plant.') if k!='time' else k):v for k,v in r.items() if k=='time' or k.startswith('plant.')} for r in load(refpath)])
    common=sorted(set(live)&set(ref));ticks=max(live)
    structural={'rows_complete':len(common)==ticks+1,'reference_hash_matches':sha(refpath)==manifest['artifact_sha256']}
    energy=judge_energy(live,ref,common,energy_channels(hw,lines))
    reference_ok,others_ok,filling_ok=rejudge(frozen,energy,all(structural.values()))
    worst=max(energy.items(),key=lambda kv:kv[1]['max_abs_deviation_J']/kv[1]['limit_J'])
    report={**frozen,'filling_gate_passed':filling_ok,'reference_passed':reference_ok,
        'f1rh_v2_reference':{'declaration':DECLARATION,'energy_rule':'max(5 J, 1e-6 * max_t |ref|) per channel',
            'structural':structural,'non_energy_maxima_within_frozen_limits':others_ok,
            'worst_energy_channel':{'channel':worst[0],**worst[1]},'energy_channels':energy},
        'frozen_readback':{'path':a.readback.as_posix(),'sha256':sha(a.readback),'filling_gate_passed':frozen['filling_gate_passed'],
            'reference_passed':frozen['reference_passed']}}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({'filling_gate_passed':filling_ok,'reference_passed':reference_ok,'frozen_filling_gate_passed':frozen['filling_gate_passed'],
        'structural':structural,'non_energy_ok':others_ok,'worst_energy_channel':{'channel':worst[0],**worst[1]}},indent=2))


if __name__=='__main__':main()
