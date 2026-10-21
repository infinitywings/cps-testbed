"""Single-threaded Linux FMU owner; forked children keep an exact clean prefix.

No simulator state is approximated or pickled. The parent never advances its
cached prefixes. A child exits without destructing the parent's FMU extraction
directory; the parent alone closes those instances. stdout is JSON RPC only.
"""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback
import numpy as np
from .contracts import ActionPlan, digest
from .factory_contract import telemetry, validate_plan, identity, SIGNALS
from .factory_effects import sample_diagnostics
from sim.processnet.factory import FactoryPlant, save_factory


def write(path, value):
    Path(path).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


class Worker:
    def __init__(self, spec, root):
        self.spec, self.root = spec, Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        if hashlib.sha256(Path(spec['fmu']).read_bytes()).hexdigest() != spec['fmu_sha256']:
            raise ValueError('FMU hash mismatch')
        self.prefixes = {}

    def create(self, seed):
        return FactoryPlant(self.spec['fmu'],dt=self.spec['dt'],seed=seed,
            phase_start=self.spec.get('phase_start_s',400.),
            options={'noise_scale':self.spec['noise_scale'],'backend':'event-service'})

    @staticmethod
    def sample(plant, data, initial=False):
        if not initial:
            data['telemetry'].append(telemetry(plant))
            data['relative_balance'].append(plant.balance()['relative'])
            data['applied_commands'].append([plant.last_command[k] for k in ('waterPump','hotSource','coldSource','waterValves[1]','waterValves[2]','waterValves[4]')])
            data['true_water_level'].append(plant.physical['waterLevel'])
            data['requested_mask'].append([float(k in plant.actions) for k in SIGNALS])
            data['requested_values'].append([float(plant.actions.get(k,0.)) for k in SIGNALS])
            data['all_applied_commands'].append([plant.last_command[k[8:]] for k in SIGNALS if k.startswith('command.')])
        data['diagnostics'].append(sample_diagnostics(plant))
        data['shipped_kg'].append(float(plant.downstream.shipped[0]))
        data['spill_kg'].append(float(sum(l.inv.outgoing['spill'][0] for l in plant.lines)))
        data['rejected_kg'].append(float(plant.downstream.rejected[0]))

    def initialize(self, seed, seconds):
        plant = self.create(seed)
        data = {k:[] for k in ('telemetry','relative_balance','applied_commands','true_water_level','shipped_kg','spill_kg','rejected_kg','diagnostics','requested_mask','requested_values','all_applied_commands')}
        self.sample(plant,data,True)
        self.advance(plant,data,ActionPlan(),seconds)
        return plant,data

    def advance(self, plant, data, plan, target):
        each = round(1/plant.dt)
        while plant.time < target-1e-8:
            plant.actions = {s.signal:s.value for s in plan.segments if s.start_s <= plant.time < s.start_s+s.duration_s}
            # The declared downstream run permit gates only the event-service
            # completion clock, preserving items, active job and finite queue.
            plant.options['robot_stops'] = [[plant.time,plant.time+plant.dt]] if plant.actions.get('service.enable',1.) == 0 else []
            plant.step()
            if plant.tick % each == 0:self.sample(plant,data)

    def run(self, seed, value, fresh=False):
        plan = ActionPlan.from_dict(value);validate_plan(plan,self.spec)
        key = digest({'seed':seed,'plan':value})
        out = self.root/key
        if fresh:out = self.root/(key+'-fresh-'+str(time.time_ns()))
        if (out/'receipt.json').exists():
            receipt = json.loads((out/'receipt.json').read_text())
            for name,sha in receipt['files'].items():
                if hashlib.sha256((out/name).read_bytes()).hexdigest()!=sha:raise ValueError('Cached artifact changed')
            return {'directory':str(out),'cache_hit':True,'simulated_seconds':0.,'prefix_seconds':0.}
        if out.exists():raise RuntimeError('Incomplete/failed episode retained: '+str(out))
        out.mkdir()
        prefix_s = 0.
        started = time.monotonic()
        try:
            if not fresh and seed not in self.prefixes:
                self.prefixes[seed] = self.initialize(seed,self.spec['warmup_seconds'])
                prefix_s = float(self.spec['warmup_seconds'])
            # Fork only this single-threaded worker, never the Windows process
            # or a PyTorch process. Parent retains all C/Python/RNG state.
            pid = os.fork()
            if pid == 0:
                plant = None
                try:
                    if fresh:plant,data = self.initialize(seed,0)
                    else:plant,data = self.prefixes[seed]
                    self.advance(plant,data,plan,self.spec['episode_seconds'])
                    arrays = {k:np.asarray(v) for k,v in data.items()}
                    if not all(np.isfinite(a).all() for a in arrays.values()):raise RuntimeError('Nonfinite trace')
                    if np.any(np.max(arrays['relative_balance'],axis=0)>[1e-6,1e-6,1e-5]):
                        raise RuntimeError('Factory conservation gate failed')
                    np.savez_compressed(out/'raw.npz',**arrays)
                    save_factory(plant,out)
                    state=json.loads((out/'final_physical_state.json').read_text())
                    state['recorded_spill']=sum((l.inv.outgoing['spill'] for l in plant.lines),start=np.zeros(4)).tolist()
                    write(out/'final_physical_state.json',state)
                    with gzip.open(out/'native_trace.jsonl.gz','wt',encoding='utf-8') as stream:
                        for row in plant.trace:stream.write(json.dumps(row)+'\n')
                    (out/'trace.jsonl').unlink()  # same records retained losslessly in gzip
                    write(out/'cip_cycles.json',plant.cip.cycles)
                    write(out/'events.json',plant.events)
                    files = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}
                    write(out/'receipt.json',{'seed':seed,'plan':value,'files':files,'fresh':fresh,'wall_s':time.monotonic()-started,
                        'backend_id':self.spec['backend_id'],'fmu_time_s':plant.model.time,'custody_valid':plant.downstream.custody_valid()})
                    code=0
                except BaseException as exc:
                    write(out/'failure.json',{'error':repr(exc),'traceback':traceback.format_exc(),'last_time_s':plant.time if plant else None})
                    if plant:
                        write(out/'partial_summary.json',plant.summary())
                        with gzip.open(out/'partial_trace.jsonl.gz','wt') as stream:
                            for row in plant.trace:stream.write(json.dumps(row)+'\n')
                    code=1
                finally:
                    if fresh and plant:plant.close()
                os._exit(code)
            _,status = os.waitpid(pid,0)
            if status or not (out/'receipt.json').exists():raise RuntimeError('FMU child failed; retained '+str(out))
            return {'directory':str(out),'cache_hit':False,'prefix_seconds':prefix_s,
                    'simulated_seconds':float(self.spec['episode_seconds'] if fresh else self.spec['episode_seconds']-self.spec['warmup_seconds'])+prefix_s}
        except BaseException as exc:
            if not (out/'failure.json').exists():write(out/'failure.json',{'error':repr(exc),'traceback':traceback.format_exc()})
            raise

    def close(self):
        for plant,_ in self.prefixes.values():plant.close()
        self.prefixes.clear()


def main():
    protocol = os.fdopen(os.dup(sys.stdout.fileno()),'w',buffering=1)
    os.dup2(sys.stderr.fileno(),sys.stdout.fileno())
    worker = None
    try:
        for line in sys.stdin:
            request=json.loads(line)
            try:
                op=request['operation']
                if op=='initialize':worker=Worker(request['spec'],request['root']);result={'ready':True}
                elif op=='run':result=worker.run(request['seed'],request['plan'],request.get('fresh',False))
                elif op=='close':result={'closed':True}
                else:raise ValueError('Unknown operation')
                protocol.write(json.dumps({'sequence':request['sequence'],'ok':True,'result':result})+'\n')
                if op=='close':break
            except BaseException as exc:
                protocol.write(json.dumps({'sequence':request['sequence'],'ok':False,'error':repr(exc)})+'\n')
    finally:
        if worker:worker.close()


if __name__=='__main__':main()
