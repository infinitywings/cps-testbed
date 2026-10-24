"""Wait for audited episodes, build media/report, then stop for visual review."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--suite',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    suite=args.suite.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    def state(phase,**values):
        (out/'finalization_progress.json').write_text(json.dumps({'phase':phase,'time':time.time(),**values},indent=2))
        print(phase,flush=True)
    def command(phase,argv):
        state(phase)
        with (out/(phase+'.console.log')).open('w') as log:
            subprocess.run([str(a) for a in argv],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    try:
        state('waiting_for_episode_audits')
        while True:
            progress=json.loads((suite/'progress.json').read_text())
            if any(c['status']=='failed' for c in progress['cases']):raise RuntimeError('Episode failed; no final output promotion')
            if progress.get('all_passed'):break
            time.sleep(5)
        comparison=suite/'comparison'
        if comparison.exists():comparison=suite/('comparison_resume_'+str(time.time_ns()))
        command('matched_comparison',[sys.executable,'-m','setup.compare_native_video_cases','--clean',suite/'normal',
            '--attack',suite/'belt_A_modification_recovery','--attack',suite/'photoeye_A_event_interception',
            '--attack',suite/'gripper_command_negative','--window','240','--output',comparison])
        command('english_media',[sys.executable,'-m','setup.finish_native_media','--suite',suite,'--output',out])
        pdf_python=Path('C:/Users/missi/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe')
        command('english_report',[pdf_python,'-m','setup.report_native_factory','--suite',suite,'--output',out])
        poppler=Path('C:/Users/missi/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin')
        qa=out/'pdf_qa';qa.mkdir(exist_ok=True)
        pdf=out/'CPS_Native_Factory_Design_and_Attack_Demonstration_EN.pdf'
        command('pdf_render',[poppler/'pdftoppm.exe','-png','-r','110',pdf,qa/'page'])
        command('pdf_info',[poppler/'pdfinfo.exe',pdf])
        state('ready_for_manual_visual_review',promoted=False)
    except Exception as exc:
        state('failed',error=repr(exc));raise

if __name__=='__main__':main()
