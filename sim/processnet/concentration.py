"""Controller/custody adapter for the actual Modelica equilibrium phase module."""
import numpy as np
from .plant import PhysicalPlant
from .control import PI, PIConfig, LatchedProtection, ProtectionRule


class ConcentratingPlant(PhysicalPlant):
    def __init__(self, *args, phase_start=400., phase_enabled=True, **kwargs):
        self.phase_state = 'IDLE'
        self.phase_since = 0.
        self.phase_start = phase_start
        self.phase_enabled = phase_enabled
        self.phase_events = []
        self.phase_pressure = PI(PIConfig(.0002, .000001, rate_per_s=1.))
        self.phase_pressure.mode = 'auto'
        self.phase_safety = LatchedProtection([
            ProtectionRule('pressure', high=40000.),
            ProtectionRule('liquid_mass', low=.2)],
            {'waterValves[3]':0., 'hotValves[3]':0., 'phaseDrain':0., 'phaseSteam':1.})
        self.phase_control = {}; self.phase_safety_record = {}
        self.held_phase_commands = {}
        super().__init__(*args, **kwargs)
        required = {'phaseM','phaseE','phaseLiquidM','phaseP','phaseCondP','phaseX','phaseProductM'}
        if not required <= set(self.physical):
            self.close(); raise ValueError('ConcentratingNetwork FMU required')
        self.initial_phase_tracer = self.physical['phaseTracer']
        self.initial_collector = self.physical['phaseCondensateM']
        names=[f'concentration.{vessel}.{field}' for vessel in ('evaporator','condenser')
               for field in ('V_t','m_D','cp_D')]
        self.phase_parameters=self.model.read(names)
        self.phase_parameters['initial_cond_total_mass_kg']=self.physical.get('phaseCondM')
        self.phase_parameters['initial_total_mass_kg']=self.physical['phaseM']
        self.phase_parameters['initial_energy_j']=self.physical['phaseE']
        self.phase_parameters['initial_tracer_kg']=self.initial_phase_tracer
        self.phase_scan_s=float(self.spec.get('phase_scan_s',.2))
        self.phase_scan_ticks=round(self.phase_scan_s/self.dt)
        if self.phase_scan_ticks<1 or abs(self.phase_scan_ticks*self.dt-self.phase_scan_s)>1e-10:
            self.close(); raise ValueError('Physical step must divide the phase controller scan')

    def transition(self, phase):
        if phase == self.phase_state: return
        record = {'time_s':self.time, 'from':self.phase_state, 'to':phase}
        self.phase_events.append(record)
        self.event('concentration_phase', self.time, old=self.phase_state, new=phase)
        self.phase_state = phase; self.phase_since = self.time

    def process_commands(self, command, p):
        if self.tick%self.phase_scan_ticks:
            command.update(self.held_phase_commands)
            return command
        if self.phase_enabled and self.phase_state == 'IDLE' and self.time >= self.phase_start:
            self.transition('FILL')
        if self.phase_state == 'FILL' and p['phaseLiquidM'] >= 3.:
            self.transition('CONCENTRATE')
        if self.phase_state == 'CONCENTRATE' and p['phaseX'] >= 2e-6:
            self.transition('READY')
        if self.phase_state == 'READY' and self.time-self.phase_since >= 5.:
            self.transition('DRAIN')
        if self.phase_state == 'DRAIN' and p['phaseLiquidM'] <= .35:
            self.transition('COMPLETE')
        command.update({'waterValves[3]':float(self.phase_state=='FILL'),
                        'hotValves[3]':float(self.phase_state=='CONCENTRATE'),
                        'coldValves[3]':float(self.phase_state in ('CONCENTRATE','READY','DRAIN')),
                        'wet[3]':1., 'phaseDrain':float(self.phase_state=='DRAIN'), 'phaseSteam':0.})
        if self.phase_state == 'CONCENTRATE':
            command['phaseSteam'], self.phase_control = self.phase_pressure.scan(-20000., -p['phaseP'], self.phase_scan_s)
            self.phase_control.update(sp=20000., pv=p['phaseP'], direction=-1., sampled_at_s=self.time)
        self.held_phase_commands={k:command[k] for k in ('waterValves[3]','hotValves[3]','coldValves[3]','wet[3]','phaseDrain','phaseSteam')}
        return command

    def process_protection(self, command, p):
        if not self.utility_scan:
            if self.phase_safety.latched:command.update(self.phase_safety.safe_outputs)
            return command
        previous = self.phase_safety.latched
        safety = {'pressure':p['phaseP'], 'liquid_mass':p['phaseLiquidM']}
        command, self.phase_safety_record = self.phase_safety.scan(safety, command, self.utility_scan_s,
            reset=bool(self.actions.get('reset.phase',0.)))
        if previous != self.phase_safety.latched or self.phase_safety_record['reset_requested']:
            self.event('protection_action', self.time, protection='phase', was_latched=previous,
                       safety_measurements=safety, **self.phase_safety_record)
        return command

    def process_ports(self, previous, current):
        # Third supply flow is now internal to the monolithic network. Only the
        # measured atmospheric product receiver is an external boundary.
        self.port_ledger = np.array([current['phaseProductM'],0.,current['phaseProductE'],0.])

    def inventory(self):
        total = super().inventory()
        if self.physical_ready and 'phaseM' in self.physical:
            total += [self.physical['phaseM'],0.,self.physical['phaseE'],0.]
        return total

    def balance(self):
        result = super().balance()
        if self.physical_ready and 'phasePumpWork' in self.physical:
            # The product pump adds shaft work to the complete factory boundary.
            work = self.physical['phasePumpWork']
            result['modelica_boundary_j'] += work
            result['residual'][2] -= work
            scale = max(1.,abs(result['initial'][2])+abs(result['incoming'][2])+
                        abs(result['modelica_boundary_j'])+abs(result['process_ambient_j']))
            result['relative'][2] = abs(result['residual'][2])/scale
            result['phase_tracer_residual_kg'] = (self.physical['phaseTracer']+
                self.physical['phaseProductTracer']-getattr(self,'initial_phase_tracer',self.physical['phaseTracer']))
        return result

    def _log(self):
        super()._log()
        if self.physical_ready:
            self.trace[-1].update(concentration={'phase':self.phase_state,'controller':self.phase_control.copy(),
                'protection':self.phase_safety_record.copy()})

    def summary(self):
        result = super().summary(); p = self.physical
        result.update(qualified_scope='IF97 equilibrium phase module with dilute tracer coupled to Modelica liquid circuits. Consult versioned phase reports for qualified configurations; no empirical mixture/cavitation/vacuum-startup claim.',
            concentration={'phase':self.phase_state,'transitions':self.phase_events,'product_kg':p['phaseProductM'],
                'product_tracer_fraction':p['phaseProductTracer']/p['phaseProductM'] if p['phaseProductM']>1e-12 else None,
                'condensate_liquid_gain_kg':p['phaseCondensateM']-self.initial_collector,
                'steam_transferred_kg':p['phaseSteamM'],'initial_tracer_kg':self.initial_phase_tracer,
                'tracer_residual_kg':p['phaseTracer']+p['phaseProductTracer']-self.initial_phase_tracer,
                'safety_latched':self.phase_safety.latched})
        return result
