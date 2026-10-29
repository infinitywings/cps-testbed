"""Plot accepted native source/line observations; never plot trial RHS as physics."""
import csv
import hashlib
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    case=ROOT/'outputs/wet_native_line_20261029/line_input_pilot_v5'
    out=ROOT/'outputs/wet_native_line_20261029/startup_plot_v1';out.mkdir(parents=True,exist_ok=False)
    os.environ['MPLCONFIGDIR']=str(out/'mplconfig')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    path=case/'line_res.csv';digest=hashlib.sha256(path.read_bytes()).hexdigest()
    with path.open(newline='') as stream:rows=[{k:(v=='True' if v in ('True','False') else float(v)) for k,v in r.items()} for r in csv.DictReader(stream)]
    t=[r['time'] for r in rows];blue='#2365a8';orange='#c47116';green='#218160';gray='#555d68'
    fig,axes=plt.subplots(4,1,figsize=(11.5,10),sharex=True,layout='constrained')
    fig.suptitle('Finite raw sources to one preparation line: observed startup prefix',fontsize=15,fontweight='bold')
    ax=axes[0];ax.step(t,[r['water.pumpCommand'] for r in rows],where='post',color=gray,label='Published pump command (both supplies)')
    ax.set(ylabel='Command',ylim=(-.05,1.05));right=ax.twinx()
    right.plot(t,[r['water.pump.actualRPM'] for r in rows],color=blue,label='Water pump RPM')
    right.plot(t,[r['stock.pump.actualRPM'] for r in rows],color=orange,linestyle='--',label='Stock pump RPM');right.set_ylabel('Actual RPM')
    handles,labels=ax.get_legend_handles_labels();h,l=right.get_legend_handles_labels();ax.legend(handles+h,labels+l,loc='upper left',fontsize=9)
    ax=axes[1]
    ax.plot(t,[r['water.pressure']/1000 for r in rows],color=blue,label='Water header')
    ax.plot(t,[r['stock.pressure']/1000 for r in rows],color=orange,linestyle='--',label='Stock header');ax.set_ylabel('Absolute pressure (kPa)');ax.legend(loc='upper left',fontsize=9)
    ax=axes[2]
    ax.step(t,[r['line[1].effective[1]'] for r in rows],where='post',color=gray,label='Published effective water-inlet command');ax.set(ylabel='Command',ylim=(-.05,1.05))
    right=ax.twinx();right.plot(t,[1000*r['line[1].waterFeed.massFlow'] for r in rows],color=green,label='Actual water flow');right.set_ylabel('Water flow (g/s)')
    handles,labels=ax.get_legend_handles_labels();h,l=right.get_legend_handles_labels();ax.legend(handles+h,labels+l,loc='upper left',fontsize=9)
    ax=axes[3];parts=['mix1','mix2','recirculation','circulation','equalizer','suction']
    initial=sum(rows[0][f'line[1].{n}.mass'] for n in parts)
    ax.plot(t,[1000*(sum(r[f'line[1].{n}.mass'] for n in parts)-initial) for r in rows],color=blue,linewidth=2.5,label='Independent mixing-section inventory gain')
    ax.plot(t,[1000*r['line[1].waterFeed.transferredMass'] for r in rows],color=green,linestyle='--',label='Integrated physical inlet transfer');ax.set(ylabel='Net liquid gain (g)',xlabel='Actual published simulation time (s)');ax.legend(loc='upper left',fontsize=9)
    for ax in axes:
        ax.grid(alpha=.22);ax.set_xlim(0,2.5)
        for event in [1.,2.]:ax.axvline(event,color='#9b5a5a',linestyle=':',linewidth=1)
    axes[0].set_title('Model consumes commands at 1.0 / 2.0 s; first public receipts at 1.1 / 2.1 s',fontsize=10,loc='left')
    fig.supxlabel('Partial trial stopped by the wall limit at 2.5 s. Stock-feed onset at 10 s was not reached. No finished product or thermal release is claimed.',fontsize=9)
    for suffix in ['png','svg']:fig.savefig(out/('partial_startup.'+suffix),dpi=160)
    plt.close(fig)
    (out/'executed_plotter.py').write_bytes(Path(__file__).read_bytes())
    result={'source_csv_sha256':digest,'observed_rows':len(rows),'end_s':t[-1],'source_unchanged':hashlib.sha256(path.read_bytes()).hexdigest()==digest,
        'scope':'Accepted published native startup prefix only; not a viewport recording or whole-factory qualification'}
    (out/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
