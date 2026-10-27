"""Source-backed figure of native lid displacement and prescribed diagnostic load."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from setup.audit_capping import local


def main():
    p=argparse.ArgumentParser();p.add_argument('--normal',type=Path,required=True);p.add_argument('--forged',type=Path,required=True)
    p.add_argument('--effect',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=False,parents=True)
    effect=json.loads(a.effect.read_text())
    if not effect['passed']:raise ValueError('Passing causal readback required')
    traces={};sources={}
    for name,folder in [('Normal',a.normal),('Forged CAP feedback',a.forged)]:
        file=folder/'capper_physics_witnesses.jsonl.gz';sources[str(file)]=hashlib.sha256(file.read_bytes()).hexdigest();points=[]
        with gzip.open(file,'rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line);v=row['diagnostic_pull'].get('A000')
                if v is None:continue
                result=json.loads((folder/'manifest.json').read_text()) if not points else None
                dt=result['plan']['physics_dt_s'] if result else dt;t=(row['frame']-v['start_frame'])*dt
                if t>3.05:continue
                dz=abs(local(v['lid']['p'],v['body'])[2]-v['reference_z'])*1000
                points.append((t,dz,v['applied_N']))
        traces[name]=points
    with (a.output/'proof_samples.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['case','relative_proof_time_s','relative_displacement_mm','prescribed_lid_force_N'])
        for name,points in traces.items():writer.writerows((name,*point) for point in points)
    fig,axes=plt.subplots(2,1,figsize=(10,6.5),sharex=True,layout='constrained')
    colors={'Normal':'#176e9c','Forged CAP feedback':'#b6452e'}
    for name,points in traces.items():
        axes[0].plot([v[0] for v in points],[v[1] for v in points],label=name,color=colors[name],lw=2)
        axes[1].plot([v[0] for v in points],[v[2] for v in points],color=colors[name],lw=2)
    axes[0].axhline(.5,color='#666666',ls='--',lw=1,label='0.5 mm proof limit')
    axes[0].set(ylabel='Actual lid-to-body displacement (mm)',ylim=(-.3,16),title='A000: a loose lid passes checkweigh, then separates')
    axes[0].legend(loc='upper right',frameon=False);axes[1].set(ylabel='Prescribed upward load (N)',xlabel='Time after each diagnostic pull starts (s)',xlim=(0,3.05),ylim=(-.05,2.2))
    for ax in axes:ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Native connected packaging component — source-matched normal / feedback replacement',fontsize=13)
    fig.savefig(a.output/'packaging_effect.png',dpi=180);fig.savefig(a.output/'packaging_effect.pdf');plt.close(fig)
    (a.output/'provenance.json').write_text(json.dumps({'raw_sha256':sources,'effect_sha256':hashlib.sha256(a.effect.read_bytes()).hexdigest(),
        'scope':'Actual native poses; force is an explicit prescribed diagnostic boundary, not a physical Q502 probe or commercial closure test. Each trace aligned to its own proof start; original absolute timestamps remain in effect summary. No full-plant qualification.'},indent=2))


if __name__=='__main__':main()
