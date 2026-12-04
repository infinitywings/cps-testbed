"""Replaceable recipe soft-PLC for the jacketed wet line (plan C1, extended for repeated production and CIP in plan D).

The controller sees only public instruments (measured masses/fractions/temperatures and the utility skid
thermometers) and acts only through the native epoch/receipt transaction path. Local protection switches stay in
the plant and are not bypassed. Each 0.1 s scan returns either None (no change) or the complete next command
payload; the runner stages one transaction per change.

Each line runs a program of steps, for example R1,CIP,R2, with no state reset between steps. Recipes R1/R2 are the
PI-frozen synthetic procedures (D2): no pasteurisation or biological claim. CIP is a water/thermal rinse (D4): no
cleaning chemistry.
"""
from dataclasses import dataclass, field

RECIPES={'R1':{'batch_kg':20.,'stock_share':.3,'setpoint_K':328.15,'hold_s':180.,'release_K':309.15},
         'R2':{'batch_kg':18.,'stock_share':.6,'setpoint_K':333.15,'hold_s':240.,'release_K':309.15}}
MIX_MIN_S=120.  # legacy cold commissioning mix time
MIX_FRACTION_GAP=3e-8  # legacy homogeneity criterion |f1 - f2|
TRANSFER_HEEL_KG=1.8  # legacy: stop mix -> reactor when the measured mixing inventory falls below this
TRANSFER_STALL_S=60.  # close mix -> reactor if the measured mixing inventory falls < 0.05 kg in this window
RELEASE_HEEL_KG=1.  # stop reactor -> buffer at this measured reactor inventory (above the 0.45 kg low switch)
BUFFER_WORKING_KG=10.  # buffer working inventory (design config); pause release above it
DISCHARGE_START_KG=2.  # buffer -> receiver when the buffer holds at least this (legacy)
DISCHARGE_STALL_S=60.  # close buffer -> receiver if the buffer falls < 0.02 kg in this window (gravity equalised)
HOLD_BAND_K=.5  # thermostat half-band around the setpoint; the hold counts only inside +-1 K
# Declared revision after C2 v2 (overshoot to 56.27 C, never back in band): the hot jacket wall and water (~7 kJ/K at
# ~70 C) keep heating after the valve closes (~1.25 K on a 20 kg batch), so heating ends early and the hold is split-range.
HEAT_ANTICIPATION_K=1.5
HOT_RESERVOIR_K=(347.15,349.15)  # hot skid thermostat 74-76 C
COLD_RESERVOIR_K=(292.15,294.15)  # cold skid thermostat 19-21 C
# CIP (D4): three water rinses through the mix tanks and transfer, the first heated to >= 45 C and circulated 60 s,
# each drained from the reactor bottom to the finite waste tank.
CIP_RINSES=3
CIP_RINSE_KG=4.
CIP_TEMPERATURE_K=318.15
CIP_CIRCULATE_S=60.
CIP_DRAIN_HEEL_KG=.6  # above the reactor's 0.45 kg low switch
LINE_VALVES=('water_inlet','stock_inlet','recirculate','to_reactor','hot_jacket','cold_jacket','to_buffer','to_waste')


@dataclass
class LineRecipe:
    line: int
    program: list
    start_s: float
    step: int=0
    phase: str='wait'
    since: float=0.
    hold_s: float=0.
    heel_share: float=0.  # controller's assumption about the heel composition (water before the first batch)
    downstream_share: float=0.  # filling plants: assumed composition of the buffer + receiver heel (not cleaned by CIP)
    stock_target: float=0.
    rinse: int=0
    rinse_start_kg: float=0.
    released: int=0  # recipe batches released to the buffer so far
    accepted: dict=field(default_factory=dict)
    log: list=field(default_factory=list)
    mark: tuple=(0.,0.)
    # W3b release hold (only with RecipePLC(release_hold=...)): the plant program's RHeldNow, RHeldSeen, RHeldEpisodes, RHeelKg.
    held_now: bool=False
    held_seen: bool=False
    held_episodes: int=0
    release_heel_kg: float=0.
    # W5 planned stop (only while RecipePLC.pstop_hold is set): the plant program's PHeldNow.
    pheld_now: bool=False

    @property
    def recipe(self):return self.program[self.step] if self.step<len(self.program) else None

    def enter(self,phase,t,why):
        self.log.append({'time_s':round(t,1),'line':self.line,'step':self.step,'program_step':self.recipe,'from':self.phase,'to':phase,'why':why})
        self.phase=phase;self.since=t


class RecipePLC:
    """Scan-based sequencer for one or two lines sharing supplies and utilities; each line runs a program of steps.

    release_hold (W3b, sim/materialflow/release_hold.py): the declared plan key. With it, a line's later batches wait at
    cool -> release while release_hold[line] is set (set before each scan by release_hold.update), and their charge plan
    uses the declared planning heel. Without it every statement and log entry is as before.
    pstop_hold (W5): while pstop_hold[line] is set no batch is charged, no CIP starts and a cooled batch waits at its
    release point (pheld_now). None (the default) leaves every statement unchanged."""
    release_mode=False  # class defaults: twins pickled before W3b (C3 checkpoints) restore without these attributes
    release_hold=None
    pstop_hold=None  # W5 planned stop (sim/materialflow/planned_stop.py): line -> hold flag, set before each scan

    def __init__(self,lines,release_hold=None):
        self.lines=[LineRecipe(i,(p.split(',') if isinstance(p,str) else list(p)),s) for i,(p,s) in enumerate(lines,1)]
        self.discharge={L.line:{'open':False,'mark':(0.,0.),'stalled_at':None} for L in self.lines}
        # Filling plants: the runner holds a line's next recipe batch while its previous batch is still being filled.
        self.downstream_hold={L.line:False for L in self.lines}
        if release_hold is not None:
            from sim.materialflow import release_hold as rh
            self.release_key=rh.check_config(release_hold);self.release_mode=True;self.planning_heel_kg=rh.PLANNING_HEEL_KG
            self.release_hold={L.line:False for L in self.lines}

    @property
    def finished(self):return all(L.recipe is None for L in self.lines)

    def scan(self,t,row,current):
        """Return the next full payload if any command changes this scan, else None."""
        cmd=dict(current);cmd['water_pump']=cmd['stock_pump']=.8;cmd['hot_pump']=cmd['cold_pump']=.8
        th=row['hot.reservoirTemperature'];tc=row['cold.reservoirTemperature']
        if th<HOT_RESERVOIR_K[0]:cmd['hot_source']=1.
        elif th>HOT_RESERVOIR_K[1]:cmd['hot_source']=0.
        if tc>COLD_RESERVOIR_K[1]:cmd['cold_source']=1.
        elif tc<COLD_RESERVOIR_K[0]:cmd['cold_source']=0.
        for L in self.lines:
            if self.release_mode:L.held_now=False
            if self.pstop_hold is not None:L.pheld_now=False
            self.step_line(L,t,row,cmd);self.step_discharge(L,t,row,cmd)
        return cmd if cmd!=current else None

    def set_line(self,L,cmd,**on):
        """Every line valve closed except the ones given (only valves present in this plant's contract)."""
        for n in LINE_VALVES:
            key=f'line{L.line}_{n}'
            if key in cmd and n!='to_receiver':cmd[key]=float(on.get(n,0.))

    def next_step(self,L,t,why):
        L.step+=1;L.hold_s=0.;L.rinse=0
        L.enter('wait' if L.recipe is not None else 'done',t,why)

    def step_discharge(self,L,t,row,cmd):
        """Buffer -> receiver whenever product is buffered; close a gravity-equalised (stalled) discharge."""
        i=L.line;b=row[f'line[{i}].measuredBufferMass'];d=self.discharge[i]
        if not d['open'] and b>=DISCHARGE_START_KG and (d['stalled_at'] is None or b>=d['stalled_at']+1.):
            d.update(open=True,mark=(t,b),stalled_at=None)
        elif d['open']:
            if b<.5:d['open']=False
            elif t-d['mark'][0]>=DISCHARGE_STALL_S:
                # Declared revision after D2 v1 (three false stalls in R2's release): while the reactor still feeds the
                # buffer, a buffer that does not fall is net filling, not gravity-equalised; restart the window instead.
                if cmd.get(f'line{i}_to_buffer'):d['mark']=(t,b)
                elif d['mark'][1]-b<.02:d.update(open=False,stalled_at=b);L.log.append({'time_s':round(t,1),'line':i,'event':'DISCHARGE STALLED','buffer_kg':round(b,3)})
                else:d['mark']=(t,b)
        cmd[f'line{i}_to_receiver']=1. if d['open'] else 0.

    def check_transfer(self,L,t,mix,after):
        if t-L.mark[0]>=TRANSFER_STALL_S:
            if L.mark[1]-mix<.05 and t-L.since>=TRANSFER_STALL_S:
                L.enter(after,t,f'TRANSFER STALLED: measured mix {mix:.3f} kg, fell {L.mark[1]-mix:.3f} kg in {TRANSFER_STALL_S:g} s')
            L.mark=(t,mix)
        if L.phase in ('transfer','cip_transfer') and mix<TRANSFER_HEEL_KG:L.enter(after,t,f'measured mix {mix:.3f} kg < heel')

    def phold(self,L):
        return bool(self.pstop_hold is not None and self.pstop_hold.get(L.line))

    def step_line(self,L,t,row,cmd):
        i=L.line
        mix=row[f'line[{i}].measuredMixMass'];reactor=row[f'line[{i}].measuredReactorMass'];buffer=row[f'line[{i}].measuredBufferMass']
        f1,f2=row[f'line[{i}].measuredFraction1'],row[f'line[{i}].measuredFraction2'];T=row[f'measuredReactorTemperature[{i}]']
        if L.recipe is None:return self.set_line(L,cmd)
        if L.recipe=='CIP':return self.step_cip(L,t,mix,reactor,T,cmd)
        r=RECIPES[L.recipe]
        # Declared revision before RQ1 (per-batch filling): a later batch is charged only once the previous one has been
        # filled down to the receiver heel, so its downstream-heel plan reads a settled buffer + receiver inventory.
        if L.phase=='wait' and t>=L.start_s and not self.downstream_hold[i] and not self.phold(L):  # W5: no charge in a stop
            # Heel-aware charging: the reactor heel (public mass) and the mix-tank heel join the batch; their composition
            # is assumed to be the previous product (water before the first batch or after CIP).
            share=r['stock_share']
            if f'line[{i}].measuredReceiverMass' in row:
                # Declared revision after F1 v1 (start-up packages diluted by the 2 kg buffer/receiver water heels): in a
                # filling plant the package is the quality point, so the batch is planned to bring the downstream heel to
                # the recipe share: s_b = s + (s - s_heel) * D / B, D = public buffer + receiver mass, B = delivered batch.
                D=buffer+row[f'line[{i}].measuredReceiverMass'];B=r['batch_kg']+reactor-TRANSFER_HEEL_KG-RELEASE_HEEL_KG
                measured=D
                # W3b: under the release hold the previous batch is still being filled at this charge; later batches are
                # planned against the declared planning heel (heel-compensated blend), the first against the measured one.
                if self.release_mode and L.released>0:D=self.planning_heel_kg
                share=r['stock_share']+(r['stock_share']-L.downstream_share)*D/B
                L.log.append({'time_s':round(t,1),'line':i,'step':L.step,'event':'charge_plan','planned_batch_share':share,
                    'downstream_heel_kg':D,'assumed_downstream_share':L.downstream_share,'delivered_batch_kg':B,
                    **({'measured_downstream_heel_kg':measured,'heel_basis':'planning' if L.released>0 else 'measured'}
                       if self.release_mode else {})})
            L.stock_target=min(max(share*(r['batch_kg']+reactor)-L.heel_share*(mix+reactor),0.),r['batch_kg']-mix)
            L.enter('water',t,f'start; mix heel {mix:.3f} kg, reactor heel {reactor:.3f} kg, assumed heel share {L.heel_share:.3f}, stock target {L.stock_target:.3f} kg')
        water_target=r['batch_kg']-L.stock_target
        if L.phase=='water' and mix>=water_target:L.enter('stock',t,f'measured mix {mix:.3f} kg >= {water_target:.3f}')
        if L.phase=='stock' and mix>=r['batch_kg']:L.enter('mix',t,f'measured mix {mix:.3f} kg >= {r["batch_kg"]:g}')
        if L.phase=='mix' and t-L.since>=MIX_MIN_S and abs(f1-f2)<MIX_FRACTION_GAP:
            L.enter('transfer',t,f'mixed {t-L.since:.1f} s, |f1-f2| {abs(f1-f2):.2e}');L.mark=(t,mix)
        if L.phase=='transfer':self.check_transfer(L,t,mix,'heat')
        if L.phase=='heat' and T>=r['setpoint_K']-HEAT_ANTICIPATION_K:L.enter('hold',t,f'reactor {T-273.15:.2f} C reached anticipation point')
        if L.phase=='hold':
            if abs(T-r['setpoint_K'])<=1.:L.hold_s+=.1
            if L.hold_s>=r['hold_s']:L.enter('cool',t,f'held {L.hold_s:.1f} s within +-1 K');L.accepted[L.step]=True
        if L.phase=='cool' and T<=r['release_K']:
            rhold=self.release_mode and self.release_hold[i];phold=self.phold(L)
            if phold:L.pheld_now=True  # W5: a planned stop holds the cooled batch at its release point (no W3b episode)
            if rhold:
                # W3b: the cooled batch waits in the reactor (cool control continues) until the receiver has drained.
                if not L.held_seen:L.log.append({'time_s':round(t,1),'line':i,'step':L.step,'event':'release_held',
                    'receiver_kg':row[f'line[{i}].measuredReceiverMass'],'buffer_kg':buffer})
                L.held_now=True;L.held_seen=True
            elif phold:pass
            else:
                if self.release_mode:
                    if L.held_seen:
                        L.held_episodes+=1;L.log.append({'time_s':round(t,1),'line':i,'step':L.step,'event':'release_hold_released',
                            'receiver_kg':row[f'line[{i}].measuredReceiverMass'],'buffer_kg':buffer})
                    L.held_seen=False;L.release_heel_kg=buffer+row[f'line[{i}].measuredReceiverMass']
                L.enter('release',t,f'reactor {T-273.15:.2f} C <= release')
        if L.phase=='release' and reactor<=RELEASE_HEEL_KG:
            L.heel_share=L.downstream_share=r['stock_share'];L.released+=1;self.next_step(L,t,f'measured reactor {reactor:.3f} kg <= heel; {L.recipe} released')
            return self.step_line(L,t,row,cmd)
        ph=L.phase;on={}
        if ph=='water':on['water_inlet']=1
        if ph=='stock':on['stock_inlet']=1
        if ph in ('water','stock','mix') and mix>4:on['recirculate']=1
        if ph=='transfer':on['to_reactor']=1
        if ph=='heat':on['hot_jacket']=1
        elif ph=='hold':
            # Split range with a dead band: heat below sp-0.5 K, cool above sp+0.5 K, both closed in between.
            key=lambda n:cmd.get(f'line{i}_{n}',0.)
            hot,cold=key('hot_jacket'),key('cold_jacket')
            if T<r['setpoint_K']-HOLD_BAND_K:hot,cold=1.,0.
            elif T>r['setpoint_K']+HOLD_BAND_K:hot,cold=0.,1.
            elif abs(T-r['setpoint_K'])<=HOLD_BAND_K*.5:hot,cold=0.,0.
            on.update(hot_jacket=hot,cold_jacket=cold)
        elif ph=='cool':on['cold_jacket']=1
        if ph=='release' and buffer<BUFFER_WORKING_KG:on['to_buffer']=1
        self.set_line(L,cmd,**on)

    def step_cip(self,L,t,mix,reactor,T,cmd):
        # W5: no CIP start during a planned stop
        if L.phase=='wait' and not self.phold(L):L.rinse=1;L.rinse_start_kg=mix;L.enter('cip_fill',t,f'CIP rinse 1 of {CIP_RINSES}; mix heel {mix:.3f} kg')
        if L.phase=='cip_fill' and mix>=L.rinse_start_kg+CIP_RINSE_KG:L.enter('cip_transfer',t,f'rinse charged, measured mix {mix:.3f} kg');L.mark=(t,mix)
        if L.phase=='cip_transfer':self.check_transfer(L,t,mix,'cip_heat' if L.rinse==1 else 'cip_drain')
        if L.phase=='cip_heat' and T>=CIP_TEMPERATURE_K:L.enter('cip_circulate',t,f'rinse {T-273.15:.2f} C >= 45 C')
        if L.phase=='cip_circulate' and t-L.since>=CIP_CIRCULATE_S:L.enter('cip_drain',t,f'circulated {t-L.since:.1f} s')
        if L.phase=='cip_drain' and reactor<=CIP_DRAIN_HEEL_KG:
            if L.rinse<CIP_RINSES:L.rinse+=1;L.rinse_start_kg=mix;L.enter('cip_fill',t,f'drained to {reactor:.3f} kg; rinse {L.rinse} of {CIP_RINSES}')
            else:
                L.heel_share=0.;L.accepted[L.step]=True;self.next_step(L,t,f'CIP complete; reactor drained to {reactor:.3f} kg')
                return self.set_line(L,cmd)
        ph=L.phase;on={}
        if ph=='cip_fill':on['water_inlet']=1;on['recirculate']=1 if mix>4 else 0
        if ph=='cip_transfer':on['to_reactor']=1
        if ph=='cip_heat':on['hot_jacket']=1
        if ph=='cip_drain':on['to_waste']=1
        self.set_line(L,cmd,**on)
