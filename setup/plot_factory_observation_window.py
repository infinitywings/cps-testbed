"""Standalone scientific figure from hash-verified development trajectories."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.audit_factory_effect_gate import verified_raw
from sim.runner.factory_effects import INDEX


def render(parent,extension,out):
    read=lambda p:json.loads(p.read_text())
    old=read(parent/'manifest.json');new=read(extension/'manifest.json')
    assert old['source']['files']==new['source']['files']
    assert old['testbed']['fmu_sha256']==new['testbed']['fmu_sha256']
    assert old['seeds']==new['seeds']==[81100,81101]
    cases={}
    for label,folder,name in [('old_clean',parent,'clean'),('cold_off',parent,'shared_cooling'),('new_clean',extension,'clean')]:
        cases[label]={r['seed']:r for r in read(folder/'cases'/name/'result.json')['rows']}
    coverage={r['seed']:r for r in read(extension/'clean_batch_coverage.json')['records']}
    inputs=[];data={};prefix={}
    for seed in old['seeds']:
        raw={}
        for label,rows in cases.items():
            folder=Path(rows[seed]['directory']);raw[label],receipt=verified_raw(folder)
            assert receipt['seed']==seed
            inputs.append({'seed':seed,'series':label,'directory':str(folder),'receipt_sha256':hashlib.sha256((folder/'receipt.json').read_bytes()).hexdigest()})
        prefix[seed]={k:bool(np.allclose(raw['new_clean'][k][:len(raw['old_clean'][k])],raw['old_clean'][k],atol=1e-8,rtol=1e-10))
                      for k in ('telemetry','diagnostics','shipped_kg')}
        assert all(prefix[seed].values()),'Cross-version clean prefix differs; do not overlay as equivalent'
        for label in ('new_clean','cold_off'):
            for key in ('shipped_kg','diagnostics'):data[f'{seed}_{label}_{key}']=raw[label][key]
    out.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(out/'plot_data.npz',**data)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.labelcolor':'#20252B',
        'text.color':'#20252B','axes.edgecolor':'#6E747B','axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,2,figsize=(11.5,8),sharex=True,sharey='row')
    fig.subplots_adjust(left=.085,right=.98,bottom=.18,top=.79,wspace=.12,hspace=.23)
    blue='#235789';orange='#B65318'
    for j,seed in enumerate(old['seeds']):
        for label,color,style in [('new_clean',blue,'-'),('cold_off',orange,'--')]:
            y=data[f'{seed}_{label}_diagnostics'][:,INDEX['B.reactor_c']]
            s=data[f'{seed}_{label}_shipped_kg'];time=np.arange(len(s))
            axes[0,j].plot(time,y,color=color,ls=style,lw=1.8)
            axes[1,j].step(time,s,color=color,ls=style,lw=1.8,where='post')
            if label=='cold_off':
                axes[0,j].plot(time[-1],y[-1],marker='s',color=color,ms=5)
                axes[1,j].plot(time[-1],s[-1],marker='s',color=color,ms=5)
        for ax in axes[:,j]:
            ax.axvspan(3600,4200,color='#C3C6CA',alpha=.3,zorder=-2)
            ax.axvline(6000,color='#40464D',ls=':',lw=1.3)
            ax.set_xlim(3000,9000);ax.set_xticks([3000,4200,6000,7500,9000])
            ax.grid(axis='y',color='#E4E6E8',lw=.7)
        axes[0,j].set_title(f'Development seed {seed}',loc='left',fontsize=12,pad=10)
        axes[0,j].set_ylim(15,80);axes[1,j].set_ylim(0,90)
        axes[1,j].set_xlabel('Simulation time (s)')
        first=coverage[seed]['batch_coverage']['B']['first_delivery_s']
        axes[1,j].text(.025,.94,f'Clean B batch 2: first delivery {first:.1f} s',
            transform=axes[1,j].transAxes,va='top',fontsize=10,
            bbox={'facecolor':'white','edgecolor':'none','alpha':.9,'pad':3})
    axes[0,0].set_ylabel('B reactor temperature (°C)')
    axes[1,0].set_ylabel('Cumulative good shipment (kg)')
    fig.suptitle('Observation-window diagnosis',x=.085,y=.97,ha='left',fontsize=20,weight='bold')
    fig.text(.085,.918,'The clean onset batch reaches delivery just after the original 6000 s endpoint.',fontsize=12)
    fig.legend([Line2D([],[],color=blue,lw=2),Line2D([],[],color=orange,ls='--',lw=2,marker='s',ms=4),
                Line2D([],[],color='#40464D',ls=':',lw=1.3)],
               ['Clean reference (9000 s)','Cold source off (retained 6000 s run)','Original endpoint'],
               loc='upper left',bbox_to_anchor=(.075,.89),frameon=False,ncol=3,fontsize=10)
    fig.text(.085,.095,'Gray band: cold-source command set to zero, 3600–4200 s. Display begins at 3000 s.',fontsize=10)
    fig.text(.085,.065,'Orange curves end at their observed horizon. Extended intervention results are pending; no extrapolation is shown.',fontsize=10)
    fig.text(.085,.035,'1 Hz physical records; event-service downstream. Clean prefixes agree across versions. Two development worlds, no population inference.',fontsize=9,color='#505760')
    for suffix in ('png','svg'):fig.savefig(out/f'observation_window.{suffix}',dpi=180,facecolor='white')
    plt.close(fig)
    manifest={'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'inputs':inputs,
        'clean_prefix_checks':prefix,'display_window_s':[3000,9000],
        'unobserved':'Cold-source-off outcomes beyond6000 s are not included.',
        'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps({'output':str(out),'clean_prefix_checks':prefix}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parent',type=Path);p.add_argument('extension',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();render(a.parent.resolve(),a.extension.resolve(),a.output.resolve())
