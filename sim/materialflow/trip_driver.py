"""Driven high-level and thermal trips (plan H): a deliberate test driver for the filling plant's local switches.

The driver reads only the public instruments, like the recipe controller, and knows the declared switch setpoints. It
never commands a vessel's inflow and outflow open together, so every high-level switch is driven with its vessel's
outlets closed and must hold its cut alone. A stage ends once the watched public masses stall (or its declared
condition holds), then dwells with its commands unchanged; the next stage starts from every line valve closed.
- 'high': a bucket brigade from the supplies. Fill the mix tanks to the inlet-high switch, then the reactor, buffer,
  waste tank and receiver each to its high switch; whenever the upstream vessel runs short, refill it to its own switch.
- 'thermal': charge the reactor, heat it with the hot jacket past the recipe range, attempt a throttled hot release to
  the buffer (the reactor temperature-high switch must cut it), then cool with the cold jacket.
"""
from collections import deque

from sim.materialflow.recipe_plc import COLD_RESERVOIR_K,HOT_RESERVOIR_K

RHO=997.047  # product medium density at 25 C, kg/m3 (mass/level/area on the RQ1 and TR1 rows)
AREA={'reactor':.03,'buffer':.03,'receiver':.05,'waste':.05}
HIGH_M={'reactor':.85,'buffer':.68,'receiver':.85,'waste':.85}  # declared switch setpoints of the plant
HIGH_KG={v:HIGH_M[v]*AREA[v]*RHO for v in HIGH_M}
TRIP_MARGIN_KG=.15  # a stalled vessel within this of its setpoint mass counts as tripped
UPSTREAM={'reactor':('mix','to_reactor'),'buffer':('reactor','to_buffer'),'receiver':('buffer','to_receiver'),'waste':('reactor','to_waste')}
PUBLIC={'mix':'measuredMixMass','reactor':'measuredReactorMass','buffer':'measuredBufferMass','receiver':'measuredReceiverMass'}
WASTE_START_KG=.5  # declared initial waste inventory; the waste tank has no public instrument, so the driver books reactor drains
STALL_WINDOW_S=5.
STALL_KG=.003  # every watched public mass moved less than this over the window
STALL_MIN_S=10.
DWELL_S={'high':20.,'high-a':20.,'high-b':20.,'thermal':60.,'hfix-drain':20.,'hfix-recirc':20.}
# Plan H-fix programs (docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md), on the CPSWetHFix plant:
# - 'hfix-drain' (HF1): charge the mix pair, then drain mix -> reactor with no heel stop, so the combined mix-low switch acts.
# - 'hfix-recirc' (HF2): charge, run recirculation by command, stop it while mix -> reactor draws mix2 (to the heel), then
#   feed the mix pair to its inlet-high switch with recirculation commanded, so inletHigh must stop recirculation too.
HFIX_CHARGE_KG=8.
HFIX_RECIRC_S=30.
# Declared revision after H1 v1 (censored at the plant build's 7,200 s stop time): the bucket brigade split into two runs that
# each fit the build, together driving all five high-level switches. 'high' is H1 v1's unchanged program.
HIGH_TARGETS={'high':('mix','reactor','buffer','waste','receiver'),'high-a':('mix','reactor','buffer','waste'),'high-b':('mix','reactor','buffer','receiver')}
RECIRCULATE_ABOVE_KG=4.  # legacy rule: recirculate only above this measured mixing inventory
STUCK_KG=.05  # a transfer moving less than this twice in a row abandons the program
# Declared revision after the development smoke (mix-low chatter): the mix pair is never drained to its low switch, which
# reads mix2 alone while mix1 refills it through the equalizer. mix -> reactor closes by command at the legacy heel instead.
MIX_HEEL_KG=1.8
LINE_VALVES=('water_inlet','stock_inlet','recirculate','to_reactor','to_buffer','to_receiver','to_waste','hot_jacket','cold_jacket','fill_a','fill_b')
# Thermal program.
CHARGE_KG=20.
RELEASE_ATTEMPT_K=338.15  # 5 K below the 343.15 K switch; the recipes hold at most 333.15 K
RELEASE_OPENING=.1  # throttled hot release, about 0.01 kg/s
HEAT_TIMEOUT_S=3000.
THERMAL_CUT_TIMEOUT_S=3000.
COOL_RELEASE_KG=.05  # the release counts as resumed once the buffer gains this after cooling starts
COOL_TIMEOUT_S=1200.


class TripDriver:
    def __init__(self,program,line=1):
        if program not in DWELL_S:raise ValueError('Unknown trip program')
        self.program=program;self.line=line;self.q=f'line[{line}].';self.p=f'line{line}_'
        self.log=[];self.events=[];self.stage=None;self.row=None;self.t=0.;self.done_at=None;self.stuck=False
        self.waste_kg=WASTE_START_KG
        self.plan=(self.high() if program in HIGH_TARGETS else self.hfix_drain() if program=='hfix-drain'
                   else self.hfix_recirc() if program=='hfix-recirc' else self.thermal())

    def mass(self,v):return self.waste_kg if v=='waste' else self.row[self.q+PUBLIC[v]]

    def full(self,v):return self.mass(v)>=HIGH_KG[v]-TRIP_MARGIN_KG

    def high(self):
        HEEL=self.heel()
        mix_full=[False]

        def fill(v):
            if v=='mix':
                yield {'name':'feed mix','open':{'water_inlet':1.,'stock_inlet':1.},'watch':['mix'],'recirculate':True};mix_full[0]=True;return
            u,valve=UPSTREAM[v];idle=0
            while not self.full(v) and not self.stuck:
                if (not mix_full[0]) if u=='mix' else not self.full(u):yield from fill(u)
                before=self.mass(u)
                yield {'name':f'{u} -> {v}','open':{valve:1.},'watch':[u] if v=='waste' else [u,v],**(HEEL if u=='mix' else {})}
                if u=='mix':mix_full[0]=False
                moved=before-self.mass(u)
                if v=='waste':self.waste_kg+=moved
                idle=idle+1 if moved<STUCK_KG else 0
                if idle>=2:self.stuck=True;self.events.append({'time_s':round(self.t,1),'event':'stuck','transfer':f'{u} -> {v}'})
        for v in HIGH_TARGETS[self.program]:
            yield from fill(v)
            if self.stuck:return

    def thermal(self):
        q=self.q;temperature=lambda r:r[f'measuredReactorTemperature[{self.line}]']
        yield {'name':'charge mix','open':{'water_inlet':1.,'stock_inlet':1.},'recirculate':True,'until':lambda r:r[q+PUBLIC['mix']]>=CHARGE_KG,'dwell':0.}
        yield {'name':'mix -> reactor','open':{'to_reactor':1.},'watch':['mix','reactor'],**self.heel()}
        yield {'name':'heat','open':{'hot_jacket':1.},'until':lambda r:temperature(r)>=RELEASE_ATTEMPT_K,'dwell':0.,'timeout':HEAT_TIMEOUT_S}
        yield {'name':'hot release attempt','open':{'hot_jacket':1.,'to_buffer':RELEASE_OPENING},'watch':['buffer'],'timeout':THERMAL_CUT_TIMEOUT_S}
        mark=self.mass('buffer')
        yield {'name':'cool','open':{'cold_jacket':1.,'to_buffer':RELEASE_OPENING},'until':lambda r:r[q+PUBLIC['buffer']]>=mark+COOL_RELEASE_KG,
            'dwell':0.,'timeout':COOL_TIMEOUT_S}

    def charge(self):
        q=self.q
        return {'name':'charge mix','open':{'water_inlet':1.,'stock_inlet':1.},'recirculate':True,
                'until':lambda r:r[q+PUBLIC['mix']]>=HFIX_CHARGE_KG,'dwell':0.}

    def hfix_drain(self):
        yield self.charge()
        yield {'name':'mix -> reactor to the mix-low switch','open':{'to_reactor':1.},'watch':['mix','reactor']}

    def hfix_recirc(self):
        yield self.charge()
        t0=self.t
        yield {'name':'recirculate by command','open':{'recirculate':1.},'until':lambda r,t0=t0:self.t>=t0+HFIX_RECIRC_S,'dwell':0.}
        yield {'name':'recirculation stopped, mix -> reactor','open':{'to_reactor':1.},'watch':['mix','reactor'],**self.heel()}
        yield {'name':'feed mix to inlet-high, recirculation commanded','open':{'water_inlet':1.,'stock_inlet':1.},
               'watch':['mix'],'recirculate':True}

    def heel(self):
        """Close mix -> reactor by command, without dwell, once the measured mixing inventory reaches the heel."""
        return {'until':lambda r:r[self.q+PUBLIC['mix']]<=MIX_HEEL_KG,'until_dwell':0.}

    def begin(self,t):
        try:spec=next(self.plan)
        except StopIteration:self.stage=None;self.done_at=t;return
        self.stage={**spec,'start_s':t,'history':deque(),'stall_s':None,'until_s':None,'recirculating':False}
        self.log.append({'time_s':round(t,1),'stage':len(self.log)+1,'name':spec['name'],'open':spec['open'],
            'masses':{v:self.mass(v) for v in ('mix','reactor','buffer','receiver','waste')}})

    def stage_over(self,t,row):
        s=self.stage
        if 'until' in s and s['until_s'] is None and s['until'](row):s['until_s']=t
        if 'watch' in s and s['stall_s'] is None:
            h=s['history'];h.append((t,[self.mass(v) for v in s['watch']]))
            while h and h[0][0]<t-STALL_WINDOW_S-1e-9:h.popleft()
            if t-s['start_s']>=STALL_MIN_S-1e-9 and h[0][0]<=t-STALL_WINDOW_S+1e-9 and all(abs(a-b)<STALL_KG for a,b in zip(h[0][1],h[-1][1])):s['stall_s']=t
        timeout='timeout' in s and t-s['start_s']>=s['timeout']-1e-9
        mark=s['until_s'] if s['until_s'] is not None else s['stall_s']
        dwell=s['until_dwell'] if s['until_s'] is not None and 'until_dwell' in s else s.get('dwell',DWELL_S[self.program])
        if timeout and mark is None:
            self.events.append({'time_s':round(t,1),'event':'timeout','stage':s['name']});reason='timeout'
        elif mark is not None and t>=mark+dwell-1e-9:reason='until' if s['until_s'] is not None else 'stall'
        else:return False
        self.log[-1].update(end_s=round(t,1),reason=reason,stall_s=s['stall_s'],until_s=s['until_s'],
            masses_end={v:self.mass(v) for v in ('mix','reactor','buffer','receiver','waste')})
        return True

    def scan(self,t,row,current):
        """Return the next full payload if any command changes this scan, else None."""
        self.row=row;self.t=t;cmd=dict(current);cmd['water_pump']=cmd['stock_pump']=.8
        if self.program=='thermal':
            cmd['hot_pump']=cmd['cold_pump']=.8
            th=row['hot.reservoirTemperature'];tc=row['cold.reservoirTemperature']
            if th<HOT_RESERVOIR_K[0]:cmd['hot_source']=1.
            elif th>HOT_RESERVOIR_K[1]:cmd['hot_source']=0.
            if tc>COLD_RESERVOIR_K[1]:cmd['cold_source']=1.
            elif tc<COLD_RESERVOIR_K[0]:cmd['cold_source']=0.
        if self.done_at is None:
            if self.stage is None or self.stage_over(t,row):self.begin(t)
            s=self.stage
            for n in LINE_VALVES:
                key=self.p+n
                if key in cmd:cmd[key]=float(s['open'].get(n,0.)) if s else 0.
            if s and s.get('recirculate'):
                s['recirculating']|=row[self.q+PUBLIC['mix']]>=RECIRCULATE_ABOVE_KG
                cmd[self.p+'recirculate']=1. if s['recirculating'] else 0.
        return cmd if cmd!=current else None
