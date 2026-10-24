"""Package manually reviewed actual-run media with inspectable provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile
ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--suite',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();suite=args.suite.resolve();out=args.output.resolve()
    review=json.loads((out/'qa/manual_review.json').read_text())
    media=json.loads((out/'media_verification.json').read_text());pdf=out/'CPS_Native_Factory_Design_and_Attack_Demonstration_EN.pdf'
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    if not review['passed'] or review['master_sha256']!=sha(Path(media['deliverables'][-1]['file'])) or review['pdf_sha256']!=sha(pdf):
        raise ValueError('Review is not bound to the current final artifacts')
    paths=[Path(r['file']) for r in media['deliverables']]+[pdf,out/'English_Captions.srt',out/'English_Transcript.md']
    for row in media['deliverables']:
        if sha(Path(row['file']))!=row['sha256'] or not row['complete_decode_passed']:raise ValueError('Final media verification mismatch')
    cases={}
    for name in ('normal','belt_A_modification_recovery','photoeye_A_event_interception','gripper_command_negative'):
        audit=json.loads((suite/name/'independent_native_audit.json').read_text())
        if not audit['passed']:raise ValueError('Episode audit failed')
        cases[name]={'run':str(suite/name),'audit_sha256':sha(suite/name/'independent_native_audit.json'),
            'checks':len(audit['checks']),'physical_deliveries':audit['jobs'],'runtime_frames':audit['runtime_frames']}
    manifest={'edition':'Native English v6 - 24 October 2026','language':'English','narration_seconds':media['narration_seconds'],
        'artifacts':[{'path':p.relative_to(out).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in paths],
        'cases':cases,'raw_frame_count':sum(c['runtime_frames'] for c in cases.values()),'manual_review':review,
        'code_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'interpretation':'Virtual testbed runtime capture, not physical hardware photography. Original events, modifications/interceptions, actual controller/physical propagation and matched finite-task references are inspectable. Synthetic English narration is postproduction.',
        'scope':'Four single-run finite tasks; no steady-capacity, statistical superiority, detector quality or bitwise robot replay claim.',
        'archive_scope':'All raw PNGs remain local; RKA episode bundles include original logs/state/source/frame hashes and selected original PNGs.'}
    (out/'delivery_manifest.json').write_text(json.dumps(manifest,indent=2))
    readme='''CPS Native Factory - English actual-run demonstration

Start with CPS_Native_Factory_Actual_Runtime_Narrated_EN.mp4 (English voice and
burned subtitles), then the 16-page English PDF. The segments folder contains
four individual actual-run clips with English evidence panels, at marked 3x
playback. All visible time values are simulation time; narrated chapter playback
speeds are explicitly labeled.

The first panel pins the initiating altered event with its event ID/timestamp;
the following panels continue along the actual consequence timeline. Compare
original/delivered values, PLC observation, commands, physical motion, release
permissions and verified output, including the matched clean delivery counter.

OpenModelica owns liquid/thermal/phase/CIP physics; Isaac owns rigid packages,
conveyor contact and the actual simulated robot. Official OpenPLC executes IEC
logic; an external ROS2/ros2_control controller executes trajectories. Vessels
and normalized gauges are process-state views, not liquid CFD. One shared arm
is intentional. The report states sensor, package and inspection model limits.

delivery_manifest.json, report_sources.json, media_verification.json, per-video
provenance and the scenario/audit archives preserve the evidence bindings.
The English narration is synthetic, generated locally. It is not recorded
hardware or human voice. The preserved failures remain separate from qualified
episodes. This package does not replace the broader detector/search benchmark.
'''
    (out/'README.txt').write_text(readme)
    package=out/'CPS_Native_Factory_Demonstration_EN.zip'
    with zipfile.ZipFile(package,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in paths+[out/'delivery_manifest.json',out/'README.txt',out/'media_verification.json',out/'report_sources.json']:
            z.write(path,path.relative_to(out).as_posix())
        for path in (out/'segments').glob('*.provenance.json'):z.write(path,path.relative_to(out).as_posix())
    receipt={'package':str(package),'bytes':package.stat().st_size,'sha256':sha(package)}
    (out/'package_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))

if __name__=='__main__':main()
