"""Report the prospective calibration amendment and every retained comparison outcome."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.run_factory_calibration_v3 import check,verify_lock
from setup.report_factory_comparison_v2 import report


def build(out,audit_path,output):
    d=check(out);lock=verify_lock(out,d)
    q=json.loads((out/'detector_gate.json').read_text())
    lines=[
        'The original v2b attempt stopped before search because MinMax reached 0.8 false-alarm runs/hour on its independent clean set, above the unchanged 0.25/hour ceiling. Its models, thresholds, scores and failure logs remain preserved.',
        '',
        'Both fitted detector models are reused unchanged. This prospective version expands calibration to 20 complete normal worlds and chooses the finite maximum calibration score for both detectors. Threshold values were locked before generating eight fresh clean-evaluation worlds; the old exposed evaluation worlds are not reused for acceptance. The clean ceiling remains 0.25 alarm runs/hour and 5% occupancy. A more conservative threshold can reduce detection sensitivity; this is not a claim of improved detector quality or a population false-alarm guarantee.',
        '',
        '| Detector | Locked threshold | Calibration hours | Independent clean alarms/hour | Independent clean occupancy |',
        '|---|---:|---:|---:|---:|']
    for name in d['matrix']['detectors']:
        cal=lock['detectors'][name];clean=q['detectors'][name]['clean_evaluation']
        lines.append(f"| {name} | {cal['threshold']:.9g} | {cal['observed']['hours']:.3f} | {clean['events_per_hour']:.6g} | {clean['alarm_fraction']:.6g} |")
    lines+=['',f"Retained parent attempt: `{d['reuse']['parent']}`. The fixed 24-cell matrix, eight-query search budget, physical backend, threat policy and admitted knowledge are unchanged."]
    report(out,audit_path,output,title_version='v3',extra_scope='\n'.join(lines))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--audit',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    build(a.directory.resolve(),a.audit.resolve(),a.output.resolve())
