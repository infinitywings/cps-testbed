"""Plot unchanged primary-derived settling measurements for the English report."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    p=argparse.ArgumentParser();p.add_argument('diagnosis',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    summary=json.loads((a.diagnosis/'summary.json').read_text())
    with (a.diagnosis/'samples.csv').open() as stream:rows=list(csv.DictReader(stream))
    t=[float(r['sim_s']) for r in rows]
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,1,figsize=(10,6),sharex=True,layout='constrained')
    axes[0].plot(t,[float(r['solver_max_rad_s']) for r in rows],label='SDK reported DOF velocity',color='#c44e35',linewidth=1.3)
    axes[0].plot(t,[float(r['encoder_max_rad_s']) for r in rows],label='Consecutive encoder positions / dt',color='#177e89',linewidth=1.3)
    axes[0].axhline(summary['unchanged_velocity_tolerance_rad_s'],linestyle='--',color='#333333',label='Existing 0.02 rad/s limit')
    axes[0].set_ylabel('Max joint speed (rad/s)');axes[0].set_ylim(-.001,.030);axes[0].legend(loc='center right',fontsize=9)
    axes[0].set_title('B000 PICK_CLEAR: target reached, SDK velocity gate never settles',loc='left',fontsize=13,fontweight='bold')
    axes[1].plot(t,[1000*float(r['tool_encoder_speed_m_s']) for r in rows],label='Tool position derivative',color='#4477aa',linewidth=1)
    axes[1].plot(t,[1000*float(r['body_encoder_speed_m_s']) for r in rows],label='Original body position derivative',color='#9966aa',linewidth=1)
    axes[1].set_ylabel('Observed speed (mm/s)');axes[1].set_xlabel('Actual simulation time (s)');axes[1].legend(loc='upper right',fontsize=9)
    for axis in axes:axis.grid(alpha=.2)
    path=a.output/'joint_settling.png';fig.savefig(path,dpi=180);plt.close(fig)
    inputs={name:hashlib.sha256((a.diagnosis/name).read_bytes()).hexdigest() for name in ('summary.json','samples.csv')}
    (a.output/'manifest.json').write_text(json.dumps({'inputs':inputs,'png_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'plot_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'interpretation':'Diagnostic comparison only. Original full cycle remains FAILED; no new native sensor qualification.'},indent=2)+'\n')
    print(path)


if __name__=='__main__':main()
