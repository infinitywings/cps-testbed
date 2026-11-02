"""Replaceable recipe soft-PLC for the jacketed wet line (plan C1).

The controller sees only public instruments (measured masses/fractions/temperatures and the utility skid
thermometers) and acts only through the native epoch/receipt transaction path. Local protection switches stay in
the plant and are not bypassed. Each 0.1 s scan returns either None (no change) or the complete next command
payload; the runner stages one transaction per change.

Recipes R1/R2 are the PI-frozen synthetic procedures (D2): no pasteurisation or biological claim.
"""
from dataclasses import dataclass, field

RECIPES={'R1':{'batch_kg':20.,'stock_share':.3,'setpoint_K':328.15,'hold_s':180.,'release_K':309.15},
         'R2':{'batch_kg':18.,'stock_share':.6,'setpoint_K':333.15,'hold_s':240.,'release_K':309.15}}
MIX_MIN_S=120.  # legacy cold commissioning mix time
MIX_FRACTION_GAP=3e-8  # legacy homogeneity criterion |f1 - f2|
TRANSFER_HEEL_KG=1.8  # legacy: stop mix -> reactor when the measured mixing inventory falls below this
HOLD_BAND_K=.5  # thermostat half-band around the setpoint; the hold counts only inside +-1 K
# Declared revision after C2 v2 (overshoot to 56.27 C, never back in band): the hot jacket wall and water (~7 kJ/K at
# ~70 C) keep heating after the valve closes (~1.25 K on a 20 kg batch), so heating ends early and the hold is split-range.
HEAT_ANTICIPATION_K=1.5
TRANSFER_STALL_S=60.  # close mix -> reactor if the measured mixing inventory falls < 0.05 kg in this window
RELEASE_HEEL_KG=1.  # stop reactor -> buffer at this measured reactor inventory (above the 0.45 kg low switch)
BUFFER_WORKING_KG=10.  # buffer working inventory (design config); pause release above it
DISCHARGE_START_KG=2.  # buffer -> receiver when the buffer holds at least this (legacy)
HOT_RESERVOIR_K=(347.15,349.15)  # hot skid thermostat 74-76 C
COLD_RESERVOIR_K=(292.15,294.15)  # cold skid thermostat 19-21 C
PHASES=('wait','water','stock','mix','transfer','heat','hold','cool','release','done')


@dataclass
class LineRecipe:
    line: int
    recipe: str
    start_s: float
    phase: str='wait'
    since: float=0.
    hold_s: float=0.
    accepted: bool | None=None
    mark: tuple=(0.,0.)
    log: list=field(default_factory=list)

    def enter(self,phase,t,why):
        self.log.append({'time_s':round(t,1),'line':self.line,'from':self.phase,'to':phase,'why':why});self.phase=phase;self.since=t


class RecipePLC:
    """Scan-based sequencer for one or two lines sharing supplies and utilities."""

    def __init__(self,lines):
        self.lines=[LineRecipe(i,r,s) for i,(r,s) in enumerate(lines,1)];self.out=None

    def public(self,row,name,i=None):
        return row[f'line[{i}].{name}'] if i is not None and not name.startswith('measuredReactorTemperature') else row[name]

    def scan(self,t,row,current):
        """Return the next full payload if any command changes this scan, else None."""
        cmd=dict(current);cmd['water_pump']=cmd['stock_pump']=.8;cmd['hot_pump']=cmd['cold_pump']=.8
        # Utility skid thermostats (local skid instruments, hysteresis).
        th=row['hot.reservoirTemperature'];tc=row['cold.reservoirTemperature']
        if th<HOT_RESERVOIR_K[0]:cmd['hot_source']=1.
        elif th>HOT_RESERVOIR_K[1]:cmd['hot_source']=0.
        if tc>COLD_RESERVOIR_K[1]:cmd['cold_source']=1.
        elif tc<COLD_RESERVOIR_K[0]:cmd['cold_source']=0.
        for L in self.lines:
            self.step_line(L,t,row,cmd)
        return cmd if cmd!=current else None

    def step_line(self,L,t,row,cmd):
        i=L.line;r=RECIPES[L.recipe];p=lambda n:f'line{i}_{n}'
        mix=row[f'line[{i}].measuredMixMass'];reactor=row[f'line[{i}].measuredReactorMass'];buffer=row[f'line[{i}].measuredBufferMass']
        f1,f2=row[f'line[{i}].measuredFraction1'],row[f'line[{i}].measuredFraction2'];T=row[f'measuredReactorTemperature[{i}]']
        water_target=r['batch_kg']*(1-r['stock_share'])
        if L.phase=='wait' and t>=L.start_s:L.enter('water',t,'start')
        if L.phase=='water' and mix>=water_target:L.enter('stock',t,f'measured mix {mix:.3f} kg >= {water_target:g}')
        if L.phase=='stock' and mix>=r['batch_kg']:L.enter('mix',t,f'measured mix {mix:.3f} kg >= {r["batch_kg"]:g}')
        if L.phase=='mix' and t-L.since>=MIX_MIN_S and abs(f1-f2)<MIX_FRACTION_GAP:
            L.enter('transfer',t,f'mixed {t-L.since:.1f} s, |f1-f2| {abs(f1-f2):.2e}');L.mark=(t,mix)
        if L.phase=='transfer':
            if t-L.mark[0]>=TRANSFER_STALL_S:
                if L.mark[1]-mix<.05 and t-L.since>=TRANSFER_STALL_S:L.enter('heat',t,f'TRANSFER STALLED: measured mix {mix:.3f} kg, fell {L.mark[1]-mix:.3f} kg in {TRANSFER_STALL_S:g} s')
                L.mark=(t,mix)
            if L.phase=='transfer' and mix<TRANSFER_HEEL_KG:L.enter('heat',t,f'measured mix {mix:.3f} kg < heel')
        if L.phase=='heat' and T>=r['setpoint_K']-HEAT_ANTICIPATION_K:L.enter('hold',t,f'reactor {T-273.15:.2f} C reached anticipation point')
        if L.phase=='hold':
            if abs(T-r['setpoint_K'])<=1.:L.hold_s+=.1
            if L.hold_s>=r['hold_s']:L.enter('cool',t,f'held {L.hold_s:.1f} s within +-1 K');L.accepted=True
        if L.phase=='cool' and T<=r['release_K']:L.enter('release',t,f'reactor {T-273.15:.2f} C <= release')
        if L.phase=='release' and reactor<=RELEASE_HEEL_KG:L.enter('done',t,f'measured reactor {reactor:.3f} kg <= heel')
        ph=L.phase
        cmd[p('water_inlet')]=1. if ph=='water' else 0.
        cmd[p('stock_inlet')]=1. if ph=='stock' else 0.
        cmd[p('recirculate')]=1. if ph in ('water','stock','mix') and mix>4 else 0.
        cmd[p('to_reactor')]=1. if ph=='transfer' else 0.
        if ph=='heat':cmd[p('hot_jacket')]=1.;cmd[p('cold_jacket')]=0.
        elif ph=='hold':
            # Split range with a dead band: heat below sp-0.5 K, cool above sp+0.5 K, both closed in between.
            if T<r['setpoint_K']-HOLD_BAND_K:cmd[p('hot_jacket')],cmd[p('cold_jacket')]=1.,0.
            elif T>r['setpoint_K']+HOLD_BAND_K:cmd[p('hot_jacket')],cmd[p('cold_jacket')]=0.,1.
            elif abs(T-r['setpoint_K'])<=HOLD_BAND_K*.5:cmd[p('hot_jacket')],cmd[p('cold_jacket')]=0.,0.
        else:cmd[p('hot_jacket')]=0.;cmd[p('cold_jacket')]=1. if ph=='cool' else 0.
        cmd[p('to_buffer')]=1. if ph=='release' and buffer<BUFFER_WORKING_KG else 0.
        cmd[p('to_receiver')]=1. if ph in ('release','done') and buffer>=DISCHARGE_START_KG else 0. if buffer<.5 else cmd.get(p('to_receiver'),0.)
