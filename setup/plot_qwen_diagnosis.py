"""Show physical results and generation failures separately for the completed studies."""
import argparse,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def plot(raw_dir,weighted_dir):
    raw=json.loads((raw_dir/'audit.json').read_text());weighted=json.loads((weighted_dir/'audit.json').read_text())
    assert raw['all_planned_outcomes_verified'] and weighted['all_planned_outcomes_verified']
    cohorts=[('Random','#287271',raw,'random'),('GA','#bb6b26',raw,'ga'),
             ('Qwen seconds','#435bb5',raw,'llm'),('Qwen weights','#8656a2',weighted,'llm')]
    fig,axes=plt.subplots(1,3,figsize=(16,4.8),constrained_layout=True)
    labels=[]
    for label,color,data,method in cohorts:
        for knowledge in ('none','manual'):
            rows=[r for r in data['runs'] if r['tester']==method and r['knowledge']==knowledge]
            labels.append(label+'\n'+knowledge+f"\n{len(rows)}/3 complete")
    for ax,key,title,ylabel in zip(axes,('d_pre','excess_d_total','tokens'),
        ('Physical score before alarm','Total physical score above paired clean','Model tokens, including failed runs'),
        ('Provisional weighted score','Provisional weighted score','Server-reported tokens')):
        for m,(label,color,data,method) in enumerate(cohorts):
            for k,knowledge in enumerate(('none','manual')):
                rows=sorted([r for r in data['runs'] if r['tester']==method and r['knowledge']==knowledge],key=lambda r:r['repeat'])
                values=[r[key] for r in rows] if key!='tokens' else [r['model'].get('reported_total_tokens',0) for r in rows]
                if key=='tokens':values += [r['model'].get('reported_total_tokens',0) for r in data['failures'] if r['tester']==method and r['knowledge']==knowledge]
                x=m*2+k
                if not values:ax.text(x,.06,'FAILED',transform=ax.get_xaxis_transform(),rotation=90,ha='center',color='#ad3636',fontsize=8);continue
                ax.scatter(x+np.linspace(-.12,.12,len(values)),values,color=color,s=35,zorder=3)
                ax.hlines(np.mean(values),x-.22,x+.22,color='#202938',linewidth=2,zorder=4)
        ax.set_xticks(range(8),labels,fontsize=6.7);ax.set_xlim(-.5,7.5);ax.set_ylabel(ylabel,fontsize=9)
        ax.set_title(title,fontsize=10);ax.grid(axis='y',color='#e0e5eb',linewidth=.6);ax.set_axisbelow(True)
        ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Matched development comparison | dots: individual runs; lines: means; missing confirmation is not zero\n'
                 '16 search-episode ceiling per run. Shared clean-FAR check FAIL: 0.333/h versus 0.25/h. No population ranking.',fontsize=11)
    fig.savefig(weighted_dir/'comparison_all_methods.png',dpi=180);fig.savefig(weighted_dir/'comparison_all_methods.pdf');plt.close(fig)
    fig,ax=plt.subplots(figsize=(12,4.6),constrained_layout=True)
    records=[]
    for label,data in [('seconds',raw),('weights',weighted)]:
        for knowledge in ('none','manual'):
            for repeat in range(3):
                rows=[r for r in data['runs']+data['failures'] if r['tester']=='llm' and r['knowledge']==knowledge and r['repeat']==repeat]
                assert len(rows)==1
                r=rows[0];model=r['model']
                records.append((f'{label}\n{knowledge} r{repeat}',model))
    bottom=np.zeros(len(records))
    for name,color,fn in [
        ('Accepted / executed','#287271',lambda m:m['accepted_proposals']),
        ('Repeated plan rejected','#d5a021',lambda m:m.get('duplicate_proposals',0)),
        ('Schema / policy rejected','#bd5555',lambda m:m['rejected_proposals']-m.get('duplicate_proposals',0)),
        ('Request / response failure','#707c8c',lambda m:m['request_failures'])]:
        values=np.array([fn(m) for _,m in records]);ax.bar(range(len(records)),values,bottom=bottom,color=color,label=name);bottom+=values
    assert all(total==m['calls'] for total,(_,m) in zip(bottom,records))
    ax.axhline(24,color='#344054',linestyle='--',linewidth=1,label='Call ceiling 24')
    ax.set_xticks(range(len(records)),[r[0] for r in records],fontsize=8);ax.set_ylabel('Model calls')
    ax.set_title('Generation outcome accounting | every retry and failure remains counted',fontsize=12)
    ax.legend(ncol=3,fontsize=8,loc='upper center');ax.set_ylim(0,max(30,float(bottom.max())+5))
    ax.spines[['top','right']].set_visible(False)
    fig.savefig(weighted_dir/'generation_outcomes.png',dpi=180);fig.savefig(weighted_dir/'generation_outcomes.pdf');plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('raw',type=Path);p.add_argument('weighted',type=Path)
    a=p.parse_args();plot(a.raw.resolve(),a.weighted.resolve())
