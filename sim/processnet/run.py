"""Run a frozen campaign with actual FMI physics and retain partial failures."""
import argparse
import hashlib
import json
import math
import shutil
from pathlib import Path
import time

from .plant import PhysicalPlant
from .experiment import Campaign, Change, CapabilityView, Point

ROOT = Path(__file__).resolve().parents[2]


def json_default(value):
    if hasattr(value, 'tolist'): return value.tolist()
    raise TypeError(type(value).__name__)


def points(phase=False):
    registry = ([Point('command.'+name, '1', 0, 1, 'actuator') for name in
             ('waterInlet', 'waterPump', 'hotSource', 'coldSource', 'hotPump', 'coldPump','phaseSteam','phaseDrain')]
            + [Point(f'command.{kind}Valves[{i}]', '1', 0, 1, 'actuator')
               for kind in ('water','hot','cold') for i in (1,2,3)]
            + [Point('sp.level', 'm', .5, 1.2, 'setpoint'),
               Point('sp.hot_temperature', 'degC', 65, 82, 'setpoint'),
               Point('sp.cold_temperature', 'degC', 15, 25, 'setpoint'),
               Point('pv.level', 'm', 0, 1.5, 'sensor'),
               Point('fault.filter_factor', '1', 1, 30, 'fault')]
            + [Point('reset.'+n, 'bool', 0, 1, 'protection') for n in
               ('supply_low', 'supply_high', 'hot_temperature', 'cold_temperature','phase')]
            + [Point(n, unit, -1e9, 1e9, 'observation') for n, unit in
               [('waterLevel', 'm'), ('waterP', 'Pa'), ('hotT', 'K'), ('coldT', 'K'),
                ('phaseP','Pa'),('phaseCondP','Pa'),('phaseT','K'),('phaseCondT','K'),('phaseX','kg/kg')]])
    return registry if phase else [p for p in registry if not (p.name.startswith(('phase','command.phase')) or p.name=='reset.phase')]


def point_values(plant, registry):
    """Resolve the declared sensor/SP/command interfaces before view projection."""
    values=dict(plant.physical)
    for point in registry:
        name=point.name
        if name.startswith('command.'):
            values[name]=plant.last_command[name[8:]]
        elif name.startswith('sp.'):
            values[name]=plant.control_log[name[3:]]['sp']
        elif name.startswith('pv.'):
            values[name]=plant.control_log[name[3:]]['pv']
        elif name.startswith('reset.'):
            values[name]=plant.actions.get(name,0.)
        elif name=='fault.filter_factor':
            values[name]=plant.actions.get(name,1.)
    return values


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fmu', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=3600)
    parser.add_argument('--dt', type=float, default=.1)
    parser.add_argument('--tolerance', type=float, default=1e-10)
    parser.add_argument('--campaign', type=Path)
    parser.add_argument('--counterfactual', action='store_true')
    parser.add_argument('--phase', action='store_true')
    parser.add_argument('--phase-off', action='store_true')
    parser.add_argument('--phase-start', type=float, default=400.)
    args = parser.parse_args()
    if not all(math.isfinite(x) and x>0 for x in (args.seconds,args.dt,args.tolerance)) or abs(args.seconds/args.dt-round(args.seconds/args.dt))>1e-7:
        parser.error('Positive finite duration/dt/tolerance and a duration aligned to dt are required')
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    spec = json.loads(args.campaign.read_text()) if args.campaign else {'id': 'nominal-development', 'changes': []}
    campaign = Campaign([Change(**c) for c in spec['changes']], scan_s=.2)
    registry = points(args.phase)
    default_actions = [p.name for p in registry if p.layer in ('actuator', 'setpoint', 'sensor')]
    profile = spec.get('threat_model', {'observations': ['waterLevel', 'waterP', 'hotT', 'coldT'], 'actions': default_actions})
    view = CapabilityView(registry, profile['observations'], profile['actions'], spec.get('knowledge', {}))
    operator = CapabilityView(registry, [], [p.name for p in registry if p.layer != 'observation'])
    for change in campaign.changes:
        (view if change.kind == 'attack' else operator).admit(change.target, change.value)
    config = json.loads((ROOT/'configs/scenarios/processnet_runtime_v1.json').read_text())
    config['plant_dt_s'] = args.dt
    for group, values in spec.get('config', {}).items():
        if isinstance(values, dict): config[group].update(values)
        else: config[group] = values
    sources = list((ROOT/'sim/processnet').glob('*.py'))+list((ROOT/'sim/plantwide').glob('*.py'))+list((ROOT/'sim/batchline').glob('*.py'))
    manifest = {'campaign': spec, 'resolved_config': config, 'dt': args.dt, 'tolerance': args.tolerance,
                'phase_enabled': args.phase and not args.phase_off, 'phase_start_s': args.phase_start,
                'counterfactual': args.counterfactual, 'fmu_sha256': hashlib.sha256(args.fmu.read_bytes()).hexdigest(),
                'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}}
    for p in (ROOT/'configs/scenarios/processnet_runtime_v1.json', ROOT/'configs/scenarios/batchline_v1.json'):
        manifest['sources'][str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
    for name in manifest['sources']:
        target=out/'frozen_source'/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,target)
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2))
    started = time.monotonic(); plant = None; result = {'completed': False}
    try:
        cls=PhysicalPlant;extra={}
        if args.phase:
            from .concentration import ConcentratingPlant
            cls=ConcentratingPlant;extra={'phase_start':args.phase_start,'phase_enabled':not args.phase_off}
        with cls(args.fmu, dt=args.dt, tolerance=args.tolerance, config=config, **extra,
                seed=spec.get('seed', 100), parameters=spec.get('parameters'),
                options={'noise_scale': 0., **spec.get('options', {})}) as plant, \
                (out/'trace.jsonl').open('w', buffering=1) as stream:
            if args.phase:
                manifest['phase_parameters']=plant.phase_parameters
                (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
            active_ids = set()
            for tick in range(round(args.seconds/args.dt)):
                active = campaign.active(plant.time, not args.counterfactual)
                next_ids = {c.identity for c in active}
                for change in campaign.changes:
                    if (change.identity in active_ids) != (change.identity in next_ids):
                        plant.event('campaign_change', plant.time, identity=change.identity,
                                    source=change.kind, target=change.target, value=change.value,
                                    applied=change.identity in next_ids)
                active_ids = next_ids
                plant.actions = {c.target: c.value for c in active}
                previous = len(plant.trace)
                plant.step()
                if len(plant.trace) > previous:
                    row = plant.trace[-1]
                    row['attacker_view'] = view.project(point_values(plant,registry))
                    stream.write(json.dumps(row)+'\n')
                if tick % round(100/args.dt) == 0:
                    print(json.dumps({'sim_s': plant.time, 'wall_s': time.monotonic()-started,
                        'hot_c': plant.hot_temperature, 'cold_c': plant.cold_temperature,
                        'phases': [[l.controller.a, l.controller.b, l.controller.c] for l in plant.lines],
                        'shipped_kg': float(plant.downstream.shipped[0])}), flush=True)
            result.update(completed=True, summary=plant.summary())
    except (Exception, KeyboardInterrupt) as exc:
        result.update(error=repr(exc), last_time_s=plant.time if plant else None)
        if plant: result['summary'] = plant.summary()
    finally:
        if plant:
            for name, records in [('events', plant.events), ('items', plant.downstream.items.values()),
                                  ('jobs', plant.downstream.completed)]:
                with (out/(name+'.jsonl')).open('w') as stream:
                    for record in records: stream.write(json.dumps(record, default=json_default)+'\n')
            for line in plant.lines:
                (out/(line.name+'_transitions.json')).write_text(json.dumps(line.controller.transitions, indent=2))
            physical = {'lines': {l.name: l.inv.x.tolist() for l in plant.lines},
                        'modelica': plant.physical, 'downstream': plant.downstream.inventory().tolist()}
            (out/'final_state.json').write_text(json.dumps(physical, indent=2))
        result['wall_s'] = time.monotonic()-started
        (out/'result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return 0 if result['completed'] else 1


if __name__ == '__main__': raise SystemExit(main())
