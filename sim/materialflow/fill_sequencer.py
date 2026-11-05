"""Headless dosing sequencer for the native filler gate (plan F1): one per line, lanes A and B on the receiver.

It stands in for the Isaac filler stations before the discrete chain is coupled (F2). Every lane indexes a virtual
package under its nozzle, opens its dosing valve only when the receiver holds enough product for every open lane,
closes at a filtered 0.99 kg (the Isaac filler's early-close rule, same filter time constant) and declares the package
done once the head has been quiet for the settle time. It reads only public instruments: the receiver load cell and
each head's mass totaliser (an ideal flow meter, declared). Commands go through the same transactions as the recipe.

Declared before RQ2 v2 (start-up purge, opt-in): every hose starts primed with water, which goes into its first package.
With purge=True a lane's first fill is a declared purge of PURGE_KG into the nozzle's purge cup, recorded apart from the
packages; its packages start only after it.
"""
import math

TARGET_KG=1.  # D5: 1 kg packages
EARLY_CLOSE_KG=.99  # configs/design/robot_packaging_commissioning_v2.json early_close_contents_kg
FILTER_S=.2  # FillerControl load filter time constant
SETTLE_S=.5  # quiet head before the package is released
INDEX_S=3.  # package exchange under the nozzle
STALL_S=5.  # an open head whose totaliser does not move for this long is closed and the package rejected
RECEIVER_LOW_KG=.05*.015*997.  # mass at the receiver's 0.015 m low switch (local protection closes the heads)
START_MARGIN_KG=.25
PURGE_KG=.25  # about 7 hose volumes (0.035 kg); RQ2 v1 washout: outflow at 99.98 % of the receiver share after 0.2 kg
LANES=('a','b')


class FillSequencer:
    def __init__(self,line,dt=.1,purge=False):
        self.line=line;self.dt=dt;self.packages=[];self.purges=[];self.log=[]
        self.lanes={L:{'state':'index','since':0.,'start_kg':0.,'filtered':0.,'last_kg':0.,'last_move':0.,'package':None,'primed':not purge}
            for L in LANES}

    def note(self,t,L,event,**info):self.log.append({'time_s':round(t,1),'line':self.line,'lane':L.upper(),'event':event,**info})

    def scan(self,t,row,cmd,production_open=True):
        """Mutate cmd in place. production_open=False stops new packages (the upstream programme is finished)."""
        i=self.line;receiver=row[f'line[{i}].measuredReceiverMass']
        for L,s in self.lanes.items():
            total=row[f'line[{i}].fill{L.upper()}.transferredMass'];key=f'line{i}_fill_{L}'
            if s['state']=='index' and t-s['since']>=INDEX_S:s.update(state='wait',since=t)
            if s['state']=='wait' and production_open:
                filling=sum(o['state']=='fill' for o in self.lanes.values())
                if receiver>=RECEIVER_LOW_KG+TARGET_KG*(filling+1)+START_MARGIN_KG:
                    uid=f'L{i}{L.upper()}{sum(p["lane"]==L.upper() for p in self.packages):03d}' if s['primed'] else f'L{i}{L.upper()}PURGE'
                    s.update(state='fill',since=t,start_kg=total,filtered=0.,last_kg=total,last_move=t,package=uid)
                    self.note(t,L,'open',package=uid,receiver_kg=round(receiver,3))
            if s['state']=='fill':
                s['filtered']+=((total-s['start_kg'])-s['filtered'])*(1-math.exp(-self.dt/FILTER_S))
                if total>s['last_kg']+1e-6:s.update(last_kg=total,last_move=t)
                if s['filtered']>=(EARLY_CLOSE_KG if s['primed'] else PURGE_KG):s.update(state='tail',since=t);self.note(t,L,'close',package=s['package'],filtered_kg=round(s['filtered'],4))
                elif t-s['last_move']>=STALL_S:
                    s.update(state='tail',since=t,stalled=True);self.note(t,L,'stall_close',package=s['package'],delivered_kg=round(total-s['start_kg'],4))
            if s['state']=='tail':
                if total>s['last_kg']+1e-6:s.update(last_kg=total,last_move=t)
                if t-s['last_move']>=SETTLE_S:
                    rejected=s.pop('stalled',False)
                    record={'package':s['package'],'line':i,'lane':L.upper(),'start_s':self.opened(L),'done_s':round(t,1),
                        'reported_kg':total-s['start_kg'],'rejected':rejected}
                    if s['primed']:self.packages.append(record)
                    else:self.purges.append({**record,'kind':'purge'});s['primed']=not rejected
                    self.note(t,L,'done',package=s['package'],reported_kg=round(total-s['start_kg'],4),rejected=rejected)
                    s.update(state='index',since=t,package=None)
            cmd[key]=1. if s['state']=='fill' else 0.

    def opened(self,L):
        return next(e['time_s'] for e in reversed(self.log) if e['lane']==L.upper() and e['event']=='open')

    def idle(self):return all(s['state'] in ('index','wait') for s in self.lanes.values())
