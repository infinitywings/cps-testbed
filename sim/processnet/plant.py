"""Dual production lines with Modelica-owned water and shared utility stocks.

This base backend uses the existing recipe and downstream service components.
The separately qualified CIP/ROS2 backend remains available in sim.plantwide;
its qualification does not transfer automatically to this physical backend.
"""
import json
from pathlib import Path
import numpy as np

from sim.batchline.physics import A, B, R
from sim.plantwide.plant import WholePlant
from .control import PI, PIConfig, LatchedProtection, ProtectionRule
from .model_exchange import ModelExchange


def initial_inputs():
    x = {'waterInlet': 0., 'waterPump': .7, 'waterFilterFactor': 1.,
         'hotSource': 0., 'hotPump': .8, 'coldSource': 0., 'coldPump': .8}
    for i in (1, 2, 3):
        x.update({f'waterValves[{i}]': 0., f'hotValves[{i}]': 0.,
                  f'coldValves[{i}]': 0., f'loadT[{i}]': 298.15, f'wet[{i}]': 0.})
    return x


class PhysicalPlant(WholePlant):
    def initial_inputs(self):
        return initial_inputs()

    def __init__(self, fmu, *, dt=.1, tolerance=1e-10, parameters=None, **kwargs):
        self.physical_ready = False
        self.model = ModelExchange(fmu, inputs=self.initial_inputs(), parameters=parameters,
                                   tolerance=tolerance, max_step=dt)
        self.output_names = [n for n, v in self.model.variables.items()
                             if v.causality == 'output' and v.type == 'Real']
        self.physical = self.model.read(self.output_names)
        overrides = kwargs.pop('overrides', {})
        if kwargs.get('config') is None:
            config = json.loads((Path(__file__).resolve().parents[2]/'configs/scenarios/processnet_runtime_v1.json').read_text())
            config['plant_dt_s'] = dt
            kwargs['config'] = config
        super().__init__(overrides=overrides, **kwargs)
        if abs(self.dt-dt) > 1e-12:
            self.model.close()
            raise ValueError('Plant config and communication interval must match')
        self.controllers = {
            'level': PI(PIConfig(2., .02, rate_per_s=1.)),
            'water_pressure': PI(PIConfig(2e-6, 2e-7, minimum=.2, rate_per_s=.3), .7),
            'hot_pressure': PI(PIConfig(2e-6, 2e-7, minimum=.2, rate_per_s=.3), .8),
            'cold_pressure': PI(PIConfig(2e-6, 2e-7, minimum=.2, rate_per_s=.3), .8),
            'hot_temperature': PI(PIConfig(.08, .0015, rate_per_s=.5), .02),
            'cold_temperature': PI(PIConfig(.1, .002, rate_per_s=.5), .02),
        }
        self.utility_scan_s = float(self.spec.get('utility_scan_s', .1))
        self.utility_scan_ticks = round(self.utility_scan_s/self.dt)
        if self.utility_scan_ticks < 1 or abs(self.utility_scan_ticks*self.dt-self.utility_scan_s)>1e-10:
            self.close(); raise ValueError('Physical step must divide the fixed utility/protection scan')
        self.held_utility_commands = {}
        self.protections = {
            'supply_low': LatchedProtection([ProtectionRule('level', low=.15)], {'waterPump': 0.}),
            'supply_high': LatchedProtection([ProtectionRule('level', high=1.35)], {'waterInlet': 0.}),
            'hot_temperature': LatchedProtection([ProtectionRule('hot_c', high=88.)], {'hotSource': 0.}),
            'cold_temperature': LatchedProtection([ProtectionRule('cold_c', low=5.)], {'coldSource': 0.}),
        }
        self.actions = {}
        self.control_log = {}
        self.protection_log = {}
        self.actuators = {}
        self.actuator_names = [name for name in self.model.variables if name.endswith('.internalPosition')]
        self.port_ledger = np.zeros(4)
        self.physical_ready = True
        self.initial = self.inventory().copy()
        self.maximum_residual = np.zeros(3)
        self.trace.clear()
        self._log()

    @property
    def hot_temperature(self):
        return self.physical['hotT'] - 273.15

    @property
    def cold_temperature(self):
        return self.physical['coldT'] - 273.15

    def _supply(self):
        # Concentrate remains the declared finite-rate external boundary.
        requests = [r for r in self.supply_requests if r[1] == B]
        total = sum(r[2] for r in requests)
        factor = min(1., self.spec['water']['concentrate_capacity_kg_s']*self.dt/total) if total else 0.
        for line, dest, requested, fraction, temperature in requests:
            packet = self.packet(requested*factor, fraction, temperature)
            line.inv.x[dest] += packet
            line.inv.incoming += packet
            self.incoming += packet

    def _utilities(self):
        old = self.physical
        command = self.initial_inputs()
        sp = {'level': 1., 'water_pressure': 70000., 'hot_pressure': 60000.,
              'cold_pressure': 60000., 'hot_temperature': 75., 'cold_temperature': 20.}
        pv = {'level': old['waterLevel'], 'water_pressure': old['waterP'],
              'hot_pressure': old['hotP'], 'cold_pressure': old['coldP'],
              'hot_temperature': self.hot_temperature, 'cold_temperature': self.cold_temperature}
        targets = {'level': 'waterInlet', 'water_pressure': 'waterPump',
                   'hot_pressure': 'hotPump', 'cold_pressure': 'coldPump',
                   'hot_temperature': 'hotSource', 'cold_temperature': 'coldSource'}
        self.utility_scan = self.tick % self.utility_scan_ticks == 0
        if self.utility_scan:
            self.control_log = {}
            for name, controller in self.controllers.items():
                setpoint = self.actions.get('sp.'+name, sp[name])
                measured = self.actions.get('pv.'+name, pv[name])
                direction = -1. if name == 'cold_temperature' else 1.
                self.held_utility_commands[targets[name]], self.control_log[name] = controller.scan(direction*setpoint, direction*measured, self.utility_scan_s)
                self.control_log[name].update(sp=setpoint, pv=measured, direction=direction, sampled_at_s=self.time)
        command.update(self.held_utility_commands)
        heat = {line.name: (heating, cooling) for line, heating, cooling in self.heat_requests}
        for i, line in enumerate(self.lines, 1):
            requesting = any(l is line and dest == A for l, dest, *_ in self.supply_requests)
            command[f'waterValves[{i}]'] = float(requesting)
            heating, cooling = heat.get(line.name, (0., 0.))
            command[f'hotValves[{i}]'] = max(0., min(1., heating/line.p['heater_w']))
            command[f'coldValves[{i}]'] = max(0., min(1., cooling))
            command[f'loadT[{i}]'] = line.inv.temperature(R)+273.15
            command[f'wet[{i}]'] = min(1., max(0., line.inv.x[R, 0]/2.))
        command = self.process_commands(command, old)
        # Typed capability admission belongs to the runner; no arbitrary FMI writes.
        for key, value in self.actions.items():
            if key.startswith('command.'): command[key[8:]] = value
        command['waterFilterFactor'] = self.actions.get('fault.filter_factor', 1.)
        safety = {'level': old['waterLevel'], 'hot_c': self.hot_temperature,
                  'cold_c': self.cold_temperature}
        for name, protection in self.protections.items():
            if not self.utility_scan:
                if protection.latched: command.update(protection.safe_outputs)
                continue
            was_latched = protection.latched
            command, self.protection_log[name] = protection.scan(safety, command, self.utility_scan_s,
                reset=bool(self.actions.get('reset.'+name, 0.)))
            record = self.protection_log[name]
            if was_latched != protection.latched or record['reset_requested']:
                self.event('protection_action', self.time, protection=name,
                           was_latched=was_latched, safety_measurements=safety.copy(), **record)
        command = self.process_protection(command, old)
        self.last_command = command.copy()
        self.model.step(self.dt, command)
        self.physical = now = self.model.read(self.output_names)
        self.actuators = self.model.read(self.actuator_names)
        if abs(self.model.time-(self.time+self.dt)) > 1e-7:
            raise RuntimeError('FMI/plant clock divergence')
        for i, line in enumerate(self.lines, 1):
            mass = now[f'waterCumOutM[{i}]']-old[f'waterCumOutM[{i}]']
            energy = now[f'waterCumOutE[{i}]']-old[f'waterCumOutE[{i}]']
            # A closing valve can still deliver water. Credit every physical transfer.
            packet = np.array([mass, 0., energy, 0.])
            line.inv.x[A] += packet
            line.inv.incoming += packet
            qh = now[f'hotCumHeat[{i}]']-old[f'hotCumHeat[{i}]']
            qc = now[f'coldCumHeat[{i}]']-old[f'coldCumHeat[{i}]']
            line.inv.x[R, 2] += qh+qc
            for q in (qh, qc):
                if q >= 0: line.inv.heat_in += q
                else: line.inv.heat_out -= q
                line.inv.heat_absolute += abs(q)
            self.branch_powers[line.name+'_heat_w'] = qh/self.dt
            self.branch_powers[line.name+'_cool_w'] = -qc/self.dt
        # Third port is an explicit external material sink in the base backend,
        # including controlled flushes. A process module must replace that boundary.
        self.port_ledger = np.array([now['waterCumOutM[3]'], 0., now['waterCumOutE[3]'], 0.])
        self.water_mass = now['waterMass']
        self.process_ports(old, now)

    def process_commands(self, command, state): return command
    def process_protection(self, command, state): return command
    def process_ports(self, previous, current): pass

    def inventory(self):
        if not self.physical_ready: return super().inventory()
        p = self.physical
        stores = np.array([p['waterMass']+p['hotM']+p['coldM'], 0.,
                           p['waterE']+p['hotE']+p['coldE'], 0.])
        return sum((line.inv.x.sum(axis=0) for line in self.lines),
                   start=stores+self.downstream.inventory())

    def balance(self):
        if not self.physical_ready: return super().balance()
        p = self.physical
        incoming = self.incoming + np.array([p['waterCumInM'], 0., p['waterCumInE'], 0.])
        waste = sum((line.inv.outgoing['waste']+line.inv.outgoing['spill'] for line in self.lines), start=np.zeros(4))
        output = waste+self.downstream.shipped+self.downstream.rejected+self.port_ledger
        source = sum(p[k+s] for k in ('hot', 'cold') for s in ('SourceHeat', 'AmbientHeat', 'PumpWork', 'Mechanical'))+p['waterPumpWork']+p['waterMechanical']
        ambient = sum(line.inv.ambient_heat for line in self.lines)
        expected = self.initial+incoming-output
        expected[2] += source+ambient
        residual = (self.inventory()-expected)[:3]
        scale = np.array([max(1., self.initial[0]+incoming[0])]*2 +
                         [max(1., abs(self.initial[2])+abs(incoming[2])+abs(source)+abs(ambient))])
        return {'residual': residual.tolist(), 'relative': (abs(residual)/scale).tolist(),
                'initial': self.initial[:3].tolist(), 'incoming': incoming[:3].tolist(),
                'outgoing': output[:3].tolist(), 'inventory': self.inventory()[:3].tolist(),
                'modelica_boundary_j': source, 'process_ambient_j': ambient}

    def _log(self):
        super()._log()
        if self.physical_ready:
            self.trace[-1].update(physical=self.physical.copy(), controls=self.control_log.copy(),
                                  protection=self.protection_log.copy(),
                                  actuators=self.actuators.copy(),
                                  applied_commands=getattr(self,'last_command',{}).copy(),
                                  actions=self.actions.copy())

    def summary(self):
        result = super().summary()
        result.update(qualified_scope='Modelica liquid water/shared utilities with recipe and event-service components. Qualification is configuration/campaign-specific; consult versioned reports. CIP/native robot evidence remains separate.',
                      modelica_events=self.model.events, final_physical=self.physical)
        return result

    def close(self): self.model.close()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()
