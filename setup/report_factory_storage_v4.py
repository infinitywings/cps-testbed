"""Render the corrected-backend pilot with version-correct reproduction steps."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.report_factory_comparison_v2 import report as base_report
from setup.run_factory_storage_v4 import check


def report(study,audit_path,output):
    d=check(study);a=json.loads(audit_path.read_text())
    if a.get('version')!=4 or 'storage_policy_checks' not in a:raise ValueError('A v4 evidence audit is required')
    # Reuse the established result tables, correcting inherited reproduction
    # text before writing the requested final artifact, never by editing history.
    with tempfile.TemporaryDirectory(prefix='cps-v4-report-') as temporary:
        path=Path(temporary)/'base.md'
        base_report(study,audit_path,path,title_version='v4',extra_scope=
            'All normal data and both models were generated/fitted on the corrected supply-storage backend. '
            'Six training worlds (four fit/two model-validation), twenty calibration worlds and eight fresh clean worlds remain disjoint. '
            'The same finite maximum-calibration-score rule is locked before fresh clean generation. '
            'Original Qwen identity, all 24 cells and eight logical search queries per cell are retained. '
            'Old-backend results and failed repair candidates are preserved separately; no cross-backend pooling.')
        text=path.read_text()
    old='Reproduction uses setup/run_factory_comparison_v2.py and setup/audit_factory_comparison_v2.py with an explicit qualified effect-gate path. V1 artifacts remain historical and were not relabelled as v2 evidence.'
    if old not in text:raise ValueError('Inherited report template changed; review reproduction wording')
    text=text.replace(old,'Reproduction uses `setup/run_factory_storage_v4.py`: prepare with an explicit qualified effect gate, then normal, train, lock, holdout, qualify, freeze and run in order. Audit with `setup/audit_factory_storage_v4.py` and report with `setup/report_factory_storage_v4.py`. Each stage writes new evidence once and retains failures. Historical v1/v2/v3 artifacts are not relabelled as v4.')
    text+='\nThe shared pool is inserted synchronously before cell threads start. This addresses the retained v3 creation race; it does not establish a runtime-efficiency ranking. Inspect recorded physical work and model costs separately.\n'
    text+='\n## Alarms before intervention\n\n| Cell | Confirmation pre-alarm fraction |\n|---|---:|\n'
    for row in a['records']:
        if row['status']=='complete':
            r=json.loads((study/'runs'/row['name']/'report.json').read_text())
            # Schema uncertainty must remain visible rather than default to zero.
            fraction=r.get('confirmation',{}).get('pre_alarm_fraction','not present; inspect episode records')
            text+=f"| {row['name']} | {fraction} |\n"
    with output.open('x',encoding='utf-8') as stream:stream.write(text)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path)
    p.add_argument('--audit',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    report(a.directory.resolve(),a.audit.resolve(),a.output.resolve())
