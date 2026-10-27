"""Source-backed force diagnostics; preserve original producer/audit outcomes."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np


def collect(folder):
    folder=Path(folder);m=json.loads((folder/'manifest.json').read_text());reference=m.get('scope','').startswith('EXTERNAL_SEALED_REFERENCE')
    file=folder/('reference_physics.jsonl.gz' if reference else 'q502_physics_witnesses.jsonl.gz')
    samples=[];previous=None;start=None;shape=None
    dt=m.get('physics_dt_s',m.get('plan',{}).get('physics_dt_s',1/120))
    with gzip.open(file,'rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);r=row['raw'];enc=r['encoders_m']['FineZ'];ev=(enc-previous)/dt if previous is not None else 0.;previous=enc
            c=r['command']
            if not c or c['fine_mode']!='FORCE':continue
            if start is None:start=row['sim_s']
            n,f=np.array(r['lid_normal_forces_N']),np.array(r['lid_friction_forces_N']);true_contact=float(np.sum((n+f)[:,:2,2],dtype=np.float64))
            shape=np.array(r['hook_normal_forces_N']).shape
            samples.append([row['sim_s']-start,c['pull_target_N'],r['lid_pull_N'],true_contact,
                            r.get('fine_solver_relative_velocity_m_s',r['fine_velocity_m_s']),ev])
    a=np.array(samples);steady=a[a[:,1]>=1.999]
    report={'folder':str(folder),'scope':m['scope'],'source_sha256':m['source_sha256'],'raw_file_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
            'hook_matrix_shape':shape,'steady_samples':len(steady),'logged_force_mean_N':float(steady[:,2].mean()),
            'inverse_contact_force_min_mean_max_N':[float(steady[:,3].min()),float(steady[:,3].mean()),float(steady[:,3].max())],
            'inverse_contact_band_fraction':float(np.mean(abs(steady[:,3]-2.)<=.15)),
            'solver_relative_velocity_mean_m_s':float(steady[:,4].mean()),'solver_relative_velocity_max_m_s':float(abs(steady[:,4]).max()),
            'encoder_derivative_max_m_s':float(abs(steady[:,5]).max()),'outcome_not_rewritten':True}
    return report,a


def main():
    p=argparse.ArgumentParser();p.add_argument('--factory',type=Path,required=True);p.add_argument('--low-gain',type=Path,required=True);p.add_argument('--high-gain',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);reports={};arrays={}
    for key,folder in [('failed_factory',a.factory),('matched_low_gain',a.low_gain),('matched_high_gain',a.high_gain)]:
        reports[key],arrays[key]=collect(folder)
        np.savetxt(a.output/(key+'.csv'),arrays[key],delimiter=',',comments='',header='relative_force_s,target_N,logged_contact_N,inverse_lid_contact_N,solver_relative_velocity_m_s,encoder_derivative_m_s')
    reports['matched_sources_identical']=reports['matched_low_gain']['source_sha256']==reports['matched_high_gain']['source_sha256']
    (a.output/'diagnostic.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,1,figsize=(10,6),constrained_layout=True)
    for key,color,label in [('matched_low_gain','#176b38','Gain 0: corrected external reference'),('matched_high_gain','#bb2929','Gain 2: matched external reference')]:
        t=arrays[key];axes[0].plot(t[:,0],t[:,3],lw=.8,label=label,color=color)
    axes[0].axhspan(1.85,2.15,color='#aaaaaa',alpha=.25,label='Frozen force band: 2.0 +/- 0.15 N')
    axes[0].set(ylabel='Actual inverse lid contact (N)',xlabel='Time after force mode starts (s)',title='Matched external-reference calibration only; no production qualification')
    axes[0].legend(fontsize=8);axes[0].grid(alpha=.2)
    t=arrays['failed_factory'];axes[1].plot(t[:,0],t[:,3],lw=.6,color='#984200');axes[1].axhspan(1.85,2.15,color='#aaaaaa',alpha=.25)
    axes[1].set(ylabel='Actual inverse lid contact (N)',xlabel='Time after force mode starts (s)',title='Original produced-package factory attempt: FAILED, retained separately')
    axes[1].grid(alpha=.2);fig.savefig(a.output/'q502_force_diagnosis.png',dpi=160);fig.savefig(a.output/'q502_force_diagnosis.pdf');plt.close(fig)
    print(json.dumps({key:{k:v for k,v in value.items() if k not in ('source_sha256',)} if isinstance(value,dict) else value for key,value in reports.items()},indent=2))


if __name__=='__main__':main()
