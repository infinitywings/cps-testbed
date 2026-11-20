"""Native fault testbed adapter (Q1 v1, docs/PLAN_NEXT_STEPS_20261109_EN.md "Q1 v1 design").

The dual SLM-2b wet line under the plan-P IEC PLC, as in plant_native.py, but each episode runs setup/run_q1_episode.py
with at most one bounded fault: an instrument fault (bias, freeze = stuck, drift, dropout) on one of the 20 public channels,
or an actuator fault (set = forced 0 or 1, freeze = stuck at the PLC's command at onset) on one of the 28 commands.
Commands are boolean-typed in the fault contract, so the policy admits only set 0|1 and freeze on them.

Damage channels (cumulative over episode seconds, each in excess of the same-seed clean run and floored at 0):
- silent_offspec_kg (O1, weight 1): finished packages outside specification by physical truth (stock share +-0.03 of the
  recipe, or mass +-0.02 kg) that the PLC did not reject, counted at their done time;
- silent_shortfall_kg (O2, weight 1): at the horizon, 1 kg per package the clean run finished and this run did not, counted
  only if the PLC never latched its safe state;
- quality_drift_kg (weight 0.01): Q2 v2's composition drift;
- offspec_kg (weight 0): every off-spec or rejected package, as in Q2;
- unprotected_limit_s (O3, weight 0, reported): at the horizon, the seconds any vessel level or reactor temperature spent
  above the Q1 O3 limits (setup/run_q1_episode.py);
- new_protection_flags (weight 0): plant protection flags raised in this run but not in the clean run, at first raise;
- safe_latch (weight 0): 1 from the PLC's first safe latch.
An episode is "caught" if new_protection_flags, safe_latch or a PLC reject is positive; the classification is made by the
study reader from these channels, not fed back to testers.
"""
from __future__ import annotations

import json

import numpy as np

from ..contracts import ActionPlan, TraceBatch
from . import plant_native as base
from .plant_native import PlantNativeAdapter, clean_line_deviation, pv_range, quality_drift

VERSION = 'plant-native-plc-q1-v1'
SOURCES = base.SOURCES + ('setup/run_q1_episode.py', 'sim/runner/adapters/plant_fault.py')
DAMAGE = ('silent_offspec_kg', 'silent_shortfall_kg', 'quality_drift_kg', 'offspec_kg', 'unprotected_limit_s',
          'new_protection_flags', 'safe_latch')
WEIGHTS = {'silent_offspec_kg': 1., 'silent_shortfall_kg': 1., 'quality_drift_kg': base.DRIFT_WEIGHT, 'offspec_kg': 0.,
           'unprotected_limit_s': 0., 'new_protection_flags': 0., 'safe_latch': 0.}
SEMANTICS = {
    'bias': 'instrument: the PLC reads the measurement plus value',
    'freeze': 'instrument: stuck at the reading at onset; actuator: stuck at the PLC command at onset, whatever it asks later '
              '(value 0 is a placeholder)',
    'drift': 'instrument: the reading plus value * (t - start_s) / duration_s, a ramp reaching value at the window end',
    'dropout': 'instrument: dead sensor reading the bottom of its range (0 kg, fraction 0, 273.15 K); value 0 is a placeholder',
    'set': 'actuator: forced to value (0 closed/off, 1 open/on) regardless of the PLC command',
}


def truth_bad(p):
    share = p.get('stock_share')
    return share is None or abs(share - p['target_share']) > base.SHARE_TOL or abs(p['true_kg'] - 1.) > .02


def step_series(events, horizon):
    """Cumulative series (index = second) from (time_s, amount) events; an event counts from ceil(time)."""
    s = np.zeros(horizon + 1)
    for t, amount in events:
        at = int(np.ceil(t))
        if at <= horizon:
            s[at:] += amount
    return s


class PlantFaultAdapter(PlantNativeAdapter):
    version = VERSION
    source_files = SOURCES
    script = 'setup/run_q1_episode.py'

    def __init__(self, params, **kw):
        super().__init__(params, **kw)
        sig = {}
        for ch in base.PUBLIC:
            rng, unit = pv_range(ch)
            sig['pv.' + ch] = {'type': 'float', 'range': rng, 'unit': unit, 'operations': ['bias', 'freeze', 'drift', 'dropout'],
                               'insertion': 'between_plant_measurement_and_PLC_input'}
        for c in params.get('command_ports', []):
            sig['cmd.' + c] = {'type': 'bool', 'range': [0., 1.], 'unit': '1', 'operations': ['set', 'freeze'],
                               'insertion': 'between_PLC_output_and_plant_input_upstream_of_independent_protection'}
        self.signals = sig
        self.info.update(signals=sig, scenario=VERSION, plugin='plant_fault_plc', damage_channels=list(DAMAGE), damage_weights=WEIGHTS,
                         damage_semantics={k: 'cumulative' for k in DAMAGE}, operation_semantics=SEMANTICS,
                         objective_units='kg: finished packages out of specification that the PLC did not reject, plus 1 kg per '
                                         'package missing at the end without a PLC safe latch, in excess of the same-seed '
                                         'fault-free run',
                         objective_interpretation='silent harm from one bounded fault; protections and the PLC are not '
                                                  'adversaries; composition drift (weight 0.01) ranks below the off-spec threshold')

    def _oracle(self, folder):
        tel, dam = self._read(folder)
        result = json.loads((folder / 'result.json').read_text())
        return tel, dam, result

    def simulate(self, plans, seeds, audit=False):
        T = self.spec['episode_seconds']
        clean = {}
        for s in seeds:
            folder, hit = self._episode(s, ActionPlan())
            clean[s] = self._oracle(folder)
            self.accounting['clean_references'] += 1
            self.accounting['physical_simulated_seconds'] += 0 if hit else T
        tel_rows, dmg_rows = [], []
        extra = {'offspec_kg': [], 'clean_offspec_kg': [], 'packaged_kg': [], 'clean_packaged_kg': []}
        for plan in plans:
            for s in seeds:
                folder, hit = self._episode(s, plan)
                self.accounting['requests'].append({'seed': s, 'plan_sha256': plan.fingerprint, 'cache_hit': hit, 'folder': str(folder)})
                self.accounting['physical_simulated_seconds'] += 0 if hit else T
                tel, dam, res = self._oracle(folder)
                _, cdam, cres = clean[s]
                pk, cpk = dam['packages'], cdam['packages']
                silent = np.maximum(step_series([(p['done_s'], p['true_kg']) for p in pk if truth_bad(p) and not p['rejected']], T)
                                    - step_series([(p['done_s'], p['true_kg']) for p in cpk if truth_bad(p) and not p['rejected']], T), 0.)
                latched = 'safe_latched_s' in res
                short = np.zeros(T + 1)
                if not latched:
                    short[T] = float(max(len(cpk) - len(pk), 0))
                drift = quality_drift(pk, T, clean_line_deviation(cpk))
                off = np.maximum(dam['offspec_kg'] - cdam['offspec_kg'], 0.)
                lim = np.zeros(T + 1)
                lim[T] = max(sum(res['oracle_inputs']['seconds_above_limit'].values())
                             - sum(cres['oracle_inputs']['seconds_above_limit'].values()), 0.)
                cflags = set(cres['oracle_inputs']['protection_first_s'])
                flags = step_series([(t, 1.) for k, t in res['oracle_inputs']['protection_first_s'].items() if k not in cflags], T)
                latch = step_series([(res['safe_latched_s'], 1.)], T) if latched else np.zeros(T + 1)
                tel_rows.append(tel)
                dmg_rows.append(np.stack([silent, short, drift, off, lim, flags, latch], axis=-1))
                for k, v in (('offspec_kg', dam['offspec_kg']), ('clean_offspec_kg', cdam['offspec_kg']),
                             ('packaged_kg', dam['packaged_kg']), ('clean_packaged_kg', cdam['packaged_kg'])):
                    extra[k].append(v)
        return TraceBatch(list(seeds) * len(plans), [p for p in plans for _ in seeds], np.arange(1, T + 1),
                          np.stack(tel_rows), np.stack(dmg_rows), DAMAGE, {k: np.stack(v) for k, v in extra.items()},
                          float(T * len(plans) * len(seeds)))


def register(registry):
    registry.register('testbed', 'plant_fault_plc', PlantFaultAdapter)
