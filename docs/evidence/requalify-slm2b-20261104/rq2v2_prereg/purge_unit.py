"""Synthetic closed loop for the purge state machine: receiver drains through two heads at 0.03 kg/s each."""
from sim.materialflow.fill_sequencer import FillSequencer,PURGE_KG
for purge in (False,True):
    f=FillSequencer(2,purge=purge);rec=20.;tot={'A':0.,'B':0.};cmd={}
    for k in range(1,12001):
        t=k*.1;row={'line[2].measuredReceiverMass':rec,'line[2].fillA.transferredMass':tot['A'],'line[2].fillB.transferredMass':tot['B']}
        f.scan(t,row,cmd)
        for L in 'AB':
            if cmd[f'line2_fill_{L.lower()}'] and rec>.75:tot[L]+=.003;rec-=.003
    first={L:min((p['start_s'] for p in f.packages if p['lane']==L),default=None) for L in 'AB'}
    print('purge',purge,'packages',len(f.packages),'purges',[(p['package'],round(p['reported_kg'],4),p['start_s'],p['done_s']) for p in f.purges],
        'first package start',first,'ids',[p['package'] for p in f.packages][:4],'all package kg in',
        (round(min(p['reported_kg'] for p in f.packages),4),round(max(p['reported_kg'] for p in f.packages),4)),'receiver end',round(rec,3))
    assert not purge or all(p['done_s']<=first[p['lane']] for p in f.purges)
