"""Versioned factory observation, intervention and physical consequence contract.

The downstream is event service. Native robot evidence is not relabelled here.
Only explicit controller interfaces are writable; physical-fault and protection
reset interfaces are deliberately absent from this profile's supported ports.
"""
import hashlib
from pathlib import Path
import numpy as np
from .contracts import digest

ROOT = Path(__file__).resolve().parents[2]
VERSION = 'factory-runner-v2'
UTILITY = ('waterLevel', 'waterP', 'hotT', 'coldT', 'hotP', 'coldP', 'phaseP', 'phaseX')
LINE_TAGS = ('LIT101', 'LIT201', 'LIT301', 'LIT401', 'TIT301', 'TIT401', 'FIT301')
TELEMETRY = list(UTILITY) + [f'{line}.{tag}' for line in ('A','B') for tag in LINE_TAGS] + ['cip.buffer_kg','cip.waste_kg','queue.items']
SIGNALS = {f'command.{name}': {'type':'float','range':[0.,1.], 'unit':'1',
    'insertion':'after_controller_before_independent_protection', 'operations':['set']}
    for name in ['waterInlet','waterPump','hotSource','coldSource','hotPump','coldPump'] +
    [f'{kind}Valves[{i}]' for kind in ('water','hot','cold') for i in (1,2,3,4)]}
SIGNALS.update({
    'service.enable': {'type':'bool','range':[0.,1.],'unit':'bool','insertion':'event_service_downstream_run_permit','operations':['set']},
    'pv.level': {'type':'float','range':[0.,1.5],'unit':'m','insertion':'utility_level_controller_measurement_only','operations':['set']},
    'sp.hot_temperature': {'type':'float','range':[65.,82.],'unit':'degC','insertion':'utility_setpoint','operations':['set']},
    'sp.cold_temperature': {'type':'float','range':[15.,25.],'unit':'degC','insertion':'utility_setpoint','operations':['set']},
})
DAMAGE = ('delivery_delay_kg_s', 'spill_kg', 'rejected_kg')


def sources():
    files = []
    for folder in ('sim/processnet','sim/plantwide','sim/batchline','configs/scenarios'):
        files.extend(p for p in (ROOT/folder).rglob('*') if p.suffix in ('.py','.json'))
    files.extend(ROOT/'sim/runner'/name for name in ('factory_contract.py','factory_worker.py','factory_effects.py','adapters/factory.py'))
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}


def identity(spec):
    return digest({'spec':spec, 'version':VERSION, 'source':sources()})


def description(spec):
    from .factory_effects import DIAGNOSTICS, EFFECT_CONTRACT, PHASES, CIP_PHASES
    return {'plugin':'factory_fmu','scenario':VERSION,'episode_seconds':spec['episode_seconds'],
        'warmup_seconds':spec['warmup_seconds'],'telemetry_period_s':1,'telemetry':TELEMETRY,
        'signals':SIGNALS,'damage_channels':list(DAMAGE),
        'damage_weights':{'delivery_delay_kg_s':1.,'spill_kg':0.,'rejected_kg':0.},
        'damage_semantics':{k:'cumulative' for k in DAMAGE},
        'objective_units':'kg*s of positive cumulative shipment deficit versus same-seed clean reference, sampled at 1 Hz',
        'objective_interpretation':'delivery delay, not destroyed material; later catch-up stops accrual but does not undo past delay',
        'physics_step_s':spec['dt'],'downstream_backend':'event-service',
        'normal_campaign':{'phase_start_s':spec.get('phase_start_s',400.)},
        'private_diagnostics':list(DIAGNOSTICS),'effect_contract':EFFECT_CONTRACT,
        'requested_signal_order':list(SIGNALS),
        'applied_command_order':[k for k in SIGNALS if k.startswith('command.')],
        'diagnostic_states':{'phase':list(PHASES),'cip':list(CIP_PHASES)},
        'controller':'qualified_factory_fixed_scans','capabilities':{'batch':False,'snapshot':'linux_fork_requires_replay_qualification','fixed_schedule':True,'online_replanning':False},
        'telemetry_provenance':'utility level is controller-seen (potentially spoofed); other utility outputs and line filtered instruments; finite CIP inventory and queue occupancy; no oracle labels',
        'audit_schema':{'shipped_kg':'true cumulative good shipment at integer seconds including time zero',
                        'clean_shipped_kg':'paired clean evaluator reference, never delivered as tester knowledge',
                        'relative_balance':'sampled material/B-tracer/process-energy residuals'},
        'fmu_sha256':spec['fmu_sha256'],'backend_id':identity(spec)}


def telemetry(plant):
    values = dict(plant.physical)
    values['waterLevel'] = plant.control_log.get('level',{}).get('pv',values['waterLevel'])
    row = [values[k] for k in UTILITY]
    row += [line.measured[tag] for line in plant.lines for tag in LINE_TAGS]
    row += [plant.cip_buffer[0],plant.cip.waste[0],len(plant.downstream.queue)]
    return np.asarray(row,float)


def validate_plan(plan, spec):
    for s in plan.segments:
        if s.signal not in SIGNALS or s.operation != 'set':
            raise ValueError('Unsupported factory intervention port or operation')
        lo, hi = SIGNALS[s.signal]['range']
        if not lo <= s.value <= hi or not spec['warmup_seconds'] <= s.start_s < spec['episode_seconds'] or s.start_s+s.duration_s > spec['episode_seconds']:
            raise ValueError('Factory plan exceeds physical interface contract')


def canonical_arrays(raw, reference):
    shipped = raw['shipped_kg']
    delay = np.r_[0.,np.cumsum(np.maximum(reference['shipped_kg'][1:]-shipped[1:],0.))]
    return np.stack([delay,raw['spill_kg'],raw['rejected_kg']],axis=-1)
