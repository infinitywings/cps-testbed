"""Four-branch FMU factory with finite indirect-heated CIP and failed-cycle retry.

The utility fluids never mix with wash liquid. Branch four feeds a finite day
tank; all valve tails remain inventory. Equipment, film and waste use the same
packet convention as the production lines. Heat is the measured FMU integral.
"""
import copy
import json
import math
from pathlib import Path
import numpy as np

from .concentration import ConcentratingPlant
from sim.plantwide.cip import CIPManager, CIPController, CIPInventory

ROOT = Path(__file__).resolve().parents[2]


class RecoverableCIP(CIPManager):
    def retry_failed(self):
        p = self.plant
        pending = self.failed - self.done
        in_progress = {t['id'] for t in self.queue}
        if self.active: in_progress.add(self.active['id'])
        accepted = []
        safe = self.free_waste_capacity() >= self.spec['charge_kg'] and p.hot_temperature > self.spec['heat_target_c']+5 and p.physical['waterLevel'] > .2
        if safe:
            for key in sorted(pending - in_progress):
                old = next(c for c in reversed(self.cycles) if c['id'] == key)
                line = next(l for l in p.lines if l.name == old['line'])
                self.queue.append({'id':key, 'line':line, 'machine':old['machine'],
                    'phase':'RECOVERY_DRAIN', 'requested_at':p.time, 'timer':0.,
                    'attempt':old.get('attempt',1)+1, 'retries_failure_at':old['completed_at']})
                accepted.append(key)
        p.event('cip_retry_request', p.time, accepted=accepted, safe=bool(safe), unresolved=sorted(pending))
        return accepted

    def after_step(self):
        if self.plant.tick%self.plant.cip_scan_ticks:return
        dt=self.plant.cip_scan_s
        task = self.active
        if task and task['phase'] == 'RECOVERY_DRAIN':
            for i in self.indices(task['machine']):
                task['line'].inv.move(i, 'waste', self.spec['drain_rate_kg_s']*dt/len(self.indices(task['machine'])))
            if self.liquid(task)[0] < 1e-10: self._phase('FILL')
        super().after_step(dt=dt)


class FactoryPlant(ConcentratingPlant):
    def __init__(self, *args, cip_overrides=None, cip_options=None, **kwargs):
        self.cip = None
        self.cip_buffer = np.zeros(4)
        self.hot_tracer = self.cold_tracer = 0.
        self._retry_held = False
        self.cip_refilling = True
        self.cip_target = None
        self.held_cip_commands={}
        super().__init__(*args, **kwargs)
        if 'waterCumOutM[4]' not in self.physical:
            self.close(); raise ValueError('FactoryNetwork with four physical branches required')
        spec = json.loads((ROOT/'configs/scenarios/plantwide_cip_v1.json').read_text())
        spec.update(utility_replacement_kg_s_each=0.)
        for key,value in (cip_overrides or {}).items():
            if key not in spec or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
                self.close(); raise ValueError('Invalid CIP override')
            spec[key]=value
        if spec['utility_replacement_kg_s_each'] != 0:
            self.close(); raise ValueError('Indirect CIP topology has no wastewater-to-utility fluid connection')
        for line in self.lines:
            old = line.inv
            line.inv = CIPInventory(line)
            line.inv.__dict__.update(old.__dict__)
            line.controller = CIPController(line.controller,line)
        self.cip = RecoverableCIP(self,spec,cip_options or {})
        self.cip_scan_s=.1
        self.cip_scan_ticks=round(self.cip_scan_s/self.dt)
        if self.cip_scan_ticks<1 or abs(self.cip_scan_ticks*self.dt-self.cip_scan_s)>1e-10:
            self.close();raise ValueError('Physical step must divide the fixed CIP scan')
        self.initial = self.inventory().copy()
        self.maximum_residual = np.zeros(3)
        self.trace.clear(); self._record()

    def initial_inputs(self):
        inputs = super().initial_inputs()
        inputs.update({'waterValves[4]':0.,'hotValves[4]':0.,'coldValves[4]':0.,'loadT[4]':298.15,'wet[4]':0.})
        return inputs

    def _supply(self):
        super()._supply()
        requests = self.cip.water_requests()
        total = sum(r[2] for r in requests)
        factor = min(1.,self.cip_buffer[0]/total) if total else 0.
        original = self.cip_buffer.copy()
        for line,index,amount,*_ in requests:
            packet = original*(amount*factor/original[0]) if original[0]>0 else np.zeros(4)
            self.cip_buffer -= packet
            line.inv.x[index] += packet; line.inv.incoming += packet
            key = 'cip-water:'+self.cip.active['id']
            line.inv.lineage[index][key] = line.inv.lineage[index].get(key,0.)+packet[0]
            self.cip.water_in_kg += packet[0]

    def process_commands(self,command,state):
        command = super().process_commands(command,state)
        scan=self.tick%self.cip_scan_ticks==0
        if scan:
            if self.cip_buffer[0] < 2.: self.cip_refilling=True
            if self.cip_buffer[0] >= 4.: self.cip_refilling=False
            command['waterValves[4]']=float(self.cip_refilling)
        else:command.update(self.held_cip_commands)
        self.cip_target=None
        port=self.cip.heat_port()
        if port:
            line,indices,power,*_=port
            liquid=line.inv.x[list(indices)].sum(axis=0)
            if liquid[0]>1e-10:
                temperature=liquid[2]/(liquid[0]*self.cp)+273.15
                # Metered process recirculation through the indirect exchanger.
                # Physical wall state limits available heat; no clipped settlement.
                gap=max(0.,state['cipWallT']-temperature)
                command['loadT[4]']=temperature
                if scan:
                    command.update({'hotValves[4]':float(power>0),
                        'wet[4]':min(self.cip.spec['heat_ua_w_k']/600.,power/max(1.,600.*gap)) if gap>0 else 0.})
                self.cip_target=(line,indices,liquid[0])
        if scan:self.held_cip_commands={k:command[k] for k in ('waterValves[4]','hotValves[4]','coldValves[4]','wet[4]')}
        return command

    def process_ports(self,previous,current):
        super().process_ports(previous,current)
        self.cip_buffer += [current['waterCumOutM[4]']-previous['waterCumOutM[4]'],0.,
                            current['waterCumOutE[4]']-previous['waterCumOutE[4]'],0.]
        q = sum(current[k+'CumHeat[4]']-previous[k+'CumHeat[4]'] for k in ('hot','cold'))
        if self.cip_target:
            line,indices,mass=self.cip_target
            for i in indices: line.inv.x[i,2] += q*line.inv.x[i,0]/mass
            if q>=0: line.inv.heat_in+=q
            else: line.inv.heat_out-=q
            line.inv.heat_absolute+=abs(q);self.cip.heat_j+=q
        elif abs(q)>1e-6:
            raise RuntimeError('Heat transfer without CIP custody')
        self.branch_powers['CIP_heat_w']=q/self.dt
        if not -1e-8<=self.cip_buffer[0]<=6.:
            raise RuntimeError('CIP day tank outside finite 6 kg operating envelope')

    def inventory(self):
        total=super().inventory()
        if self.cip is not None: total+=self.cip.inventory()+self.cip_buffer
        return total

    def balance(self):
        result=super().balance()
        if self.cip is None: return result
        # Legacy line drains are transfers to the finite CIP waste tank.
        # Replace those external entries with actual waste discharge once.
        correction=self.cip.external_waste-sum((l.inv.outgoing['waste'] for l in self.lines),start=np.zeros(4))
        result['outgoing']=(np.array(result['outgoing'])+correction[:3]).tolist()
        residual=np.array(result['residual'])+correction[:3]
        result['residual']=residual.tolist()
        scale=np.array([max(1.,result['initial'][0]+result['incoming'][0])]*2+
            [max(1.,abs(result['initial'][2])+abs(result['incoming'][2])+abs(result['modelica_boundary_j'])+abs(result['process_ambient_j']))])
        result['relative']=(abs(residual)/scale).tolist()
        return result

    def _log(self):
        if self.cip is None: super()._log()

    def _record(self):
        super()._log()
        self.trace[-1].update(cip=self.cip.telemetry(),cip_buffer=self.cip_buffer.tolist())

    def step(self):
        retry=bool(self.actions.get('reset.cip',0.))
        if retry and not self._retry_held:self.cip.retry_failed()
        self._retry_held=retry
        super().step();self.cip.after_step()
        if self.tick%round(self.spec['logging']['period_s']/self.dt)==0:self._record()

    def summary(self):
        result=super().summary()
        if self.cip is not None:
            result['cip']={**self.cip.telemetry(),'unresolved_failures':sorted(self.cip.failed-self.cip.done),
                'false_clean_completions':sum(c['control_success'] and not c['true_clean'] for c in self.cip.cycles),
                'buffer':self.cip_buffer.tolist(),'topology':'finite day tank, indirect heat, once-through wash; clean utility fluids isolated'}
        result['qualified_scope']='Four-branch FMU with phase module and finite CIP. Qualification requires the versioned campaign evidence; event service is not native robot evidence.'
        return result


def save_factory(plant,output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    (output/'summary.json').write_text(json.dumps(plant.summary(),indent=2))
    physical={'lines':{l.name:{'inventory':l.inv.x.tolist(),'lineage':l.inv.lineage} for l in plant.lines},
        'modelica':plant.physical,'cip':plant.cip.physical_state(),'cip_buffer':plant.cip_buffer.tolist(),
        'downstream':plant.downstream.inventory().tolist(),'queue_ids':list(plant.downstream.queue),'active_job':plant.downstream.active}
    (output/'final_physical_state.json').write_text(json.dumps(physical,indent=2))
    for name,records in [('trace',plant.trace),('events',plant.events),('jobs',plant.downstream.completed),
                         ('items',plant.downstream.items.values()),('cip_cycles',plant.cip.cycles)]:
        with (output/(name+'.jsonl')).open('w') as stream:
            for row in records:stream.write(json.dumps(row,default=lambda v:v.tolist())+'\n')
    for line in plant.lines:
        (output/(line.name+'_transitions.json')).write_text(json.dumps(line.controller.transitions,indent=2))
