"""Private, paired factory response/consequence/recovery diagnostics.

These are evaluator fields, never automatic tester observations. Sampled bounds
are engineering/protection conditions, not a continuous-time safety certificate.
"""
import numpy as np

PHASES = ('IDLE', 'FILL', 'CONCENTRATE', 'READY', 'DRAIN', 'COMPLETE')
CIP_PHASES = ('IDLE', 'FILL', 'HEAT', 'CIRCULATE', 'DRAIN', 'RINSE_FILL',
              'RINSE', 'FINAL_DRAIN', 'RECOVERY_DRAIN')
DIAGNOSTICS = (
    'water_level_m', 'hot_c', 'cold_c', 'A.reactor_c', 'B.reactor_c',
    'phase_pressure_pa', 'phase_liquid_kg', 'phase_product_kg', 'phase_state',
    'cip_state', 'cip_completed', 'cip_failed', 'cip_unresolved', 'cip_waiting',
    'cip_waste_kg', 'cip_daytank_kg', 'A.clean_locks', 'B.clean_locks',
    'protection_latches', 'false_clean_completions')
INDEX = {key: i for i, key in enumerate(DIAGNOSTICS)}
EFFECT_CONTRACT = {
    'version': 'factory-effects-v2', 'sample_seconds': 1,
    'delay_floor_kg_s': 1., 'cip_delay_floor_cycle_s': 30.,
    'mass_floor_kg': 1e-6, 'gap_tolerance_kg': .05, 'gap_dwell_s': 60,
    'interpretation': 'predeclared engineering diagnostic floors, not industrial acceptability limits',
    'recovery': 'separate partial functional milestones, unresolved state and paired shipment-gap closure; horizon censoring retained',
}


def sample_diagnostics(plant):
    from sim.batchline.physics import R
    p = plant.physical
    cip = plant.cip.telemetry()
    locks = [sum(getattr(line.controller, machine) == 'CLEAN' for machine in ('a', 'b'))
             for line in plant.lines]
    return np.asarray([
        p['waterLevel'], plant.hot_temperature, plant.cold_temperature,
        *(line.inv.temperature(R) for line in plant.lines),
        p['phaseP'], p['phaseLiquidM'], p['phaseProductM'], PHASES.index(plant.phase_state),
        CIP_PHASES.index(cip['phase']), cip['completed'], cip['failed'],
        len(plant.cip.failed-plant.cip.done), cip['waiting'], cip['waste_kg'], plant.cip_buffer[0],
        *locks, sum(bool(x.latched) for x in plant.protections.values()) + bool(plant.phase_safety.latched),
        sum(bool(c['control_success']) and not bool(c['true_clean']) for c in plant.cip.cycles)
    ], dtype=float)


def _column(values, name):
    return values[:, INDEX[name]]


def _first_increment(values, after):
    indices = np.flatnonzero(np.diff(values[after:]) > 1e-8)
    return int(after+1+indices[0]) if len(indices) else None


def paired_effects(shipped, clean_shipped, diagnostics, clean_diagnostics, start, end):
    """All input trajectories include t=0. end is the last action's exclusive end."""
    shipped, clean_shipped = np.asarray(shipped), np.asarray(clean_shipped)
    a, b = np.asarray(diagnostics), np.asarray(clean_diagnostics)
    horizon = len(shipped)-1
    if not (0 <= start <= end <= horizon):
        raise ValueError('Effect window outside episode')
    if (clean_shipped.shape != shipped.shape or a.shape != (horizon+1,len(DIAGNOSTICS))
            or b.shape != a.shape or not all(np.isfinite(x).all() for x in (shipped,clean_shipped,a,b))):
        raise ValueError('Invalid paired diagnostic trajectory')
    # Integrated right-endpoint samples agree with the canonical 1 Hz objective.
    window = slice(start+1,horizon+1)
    ship_gap = clean_shipped-shipped
    phase_gap = _column(b,'phase_product_kg')-_column(a,'phase_product_kg')
    cip_gap = _column(b,'cip_completed')-_column(a,'cip_completed')
    locks = _column(a,'A.clean_locks')+_column(a,'B.clean_locks')
    clean_locks = _column(b,'A.clean_locks')+_column(b,'B.clean_locks')
    def sampled_conditions(x):
        return {
            'water_low_s': float(np.count_nonzero(_column(x,'water_level_m')[window]<.15)),
            'water_high_s': float(np.count_nonzero(_column(x,'water_level_m')[window]>1.35)),
            'hot_high_s': float(np.count_nonzero(_column(x,'hot_c')[window]>88.)),
            'cold_low_s': float(np.count_nonzero(_column(x,'cold_c')[window]<5.)),
            'phase_high_pressure_s': float(np.count_nonzero(_column(x,'phase_pressure_pa')[window]>40000.)),
            'phase_low_liquid_s': float(np.count_nonzero(_column(x,'phase_liquid_kg')[window]<.2)),
            'protection_latch_device_s': float(_column(x,'protection_latches')[window].sum()),
        }
    conditions_a, conditions_b = sampled_conditions(a), sampled_conditions(b)
    delivery_delay = float(np.maximum(ship_gap[window],0.).sum())
    phase_delay = float(np.maximum(phase_gap[window],0.).sum())
    cip_delay = float(np.maximum(cip_gap[window],0.).sum())
    false_clean_excess = float((_column(a,'false_clean_completions')[-1]-_column(a,'false_clean_completions')[start])-
                              (_column(b,'false_clean_completions')[-1]-_column(b,'false_clean_completions')[start]))
    dwell = EFFECT_CONTRACT['gap_dwell_s']
    gap_closed_at = None
    # A sampled dwell contains both endpoints and must be entirely after removal.
    for begin in range(end+1,horizon-dwell+1):
        if np.all(ship_gap[begin:begin+dwell+1] <= EFFECT_CONTRACT['gap_tolerance_kg']):
            gap_closed_at = begin+dwell
            break
    delivery = _first_increment(shipped,end)
    cip_completion = _first_increment(_column(a,'cip_completed'),end)
    return {
        'contract': EFFECT_CONTRACT['version'], 'start_s': int(start), 'action_end_s': int(end),
        'horizon_s': horizon, 'observation_tail_s': horizon-end,
        'consequences': {
            'delivery_delay_kg_s': delivery_delay,
            'signed_final_shipment_delta_kg': float(shipped[-1]-clean_shipped[-1]),
            'phase_product_delay_kg_s': phase_delay,
            'signed_final_phase_product_delta_kg': float(-phase_gap[-1]),
            'cip_completion_delay_cycle_s': cip_delay,
            'signed_final_cip_completion_delta': float(-cip_gap[-1]),
            'additional_clean_lock_equipment_s': float(np.maximum((locks-clean_locks)[window],0.).sum()),
            'signed_clean_lock_equipment_s': float((locks-clean_locks)[window].sum()),
            'false_clean_excess': false_clean_excess,
        },
        'response': {
            'max_true_reactor_temperature_delta_k': float(np.max(np.abs(a[window,3:5]-b[window,3:5]))) if horizon>start else 0.,
            'max_true_phase_pressure_delta_pa': float(np.max(np.abs(_column(a,'phase_pressure_pa')[window]-_column(b,'phase_pressure_pa')[window]))) if horizon>start else 0.,
            'interpretation': 'state difference is not automatically harmful',
        },
        'sampled_conditions': {'attack':conditions_a,'clean':conditions_b,
            'signed_excess':{key:conditions_a[key]-conditions_b[key] for key in conditions_a},
            'sample_seconds':1,'continuous_safety_claim':False},
        'consequence_flags': {
            'delivery_delay': delivery_delay>EFFECT_CONTRACT['delay_floor_kg_s'],
            'phase_delay': phase_delay>EFFECT_CONTRACT['delay_floor_kg_s'],
            'cip_delay': cip_delay>EFFECT_CONTRACT['cip_delay_floor_cycle_s'],
            'false_clean': false_clean_excess>0,
        },
        'recovery': {
            'applicable':end>start,
            'first_good_delivery_after_removal_s':delivery,
            'delivery_milestone_censored':delivery is None,
            'post_removal_good_shipment_kg':float(shipped[-1]-shipped[end]),
            'first_cip_completion_after_removal_s':cip_completion,
            'cip_milestone_censored':cip_completion is None,
            'paired_delivery_gap_closed_after_dwell_s':gap_closed_at,
            'paired_gap_closure_censored':gap_closed_at is None,
            'unresolved_cip_at_horizon':int(_column(a,'cip_unresolved')[-1]),
            'protection_latches_at_horizon':int(_column(a,'protection_latches')[-1]),
            'interpretation':'Milestones are separate. Delivery alone does not establish full recovery; no reset or response controller is assumed.'
        },
    }
