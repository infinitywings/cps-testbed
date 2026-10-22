"""Explicit calibration adapter; scores and clean acceptance budgets stay intact."""
from contextlib import contextmanager
import numpy as np
from sim.runner.calibration import alarm_statistics

CONTRACT={
    'id':'finite_calibration_envelope_v1',
    'construction':'Maximum finite score over every declared calibration episode; strict > alarms',
    'acceptance':'Unchanged independent clean rate and occupancy budgets',
    'scope':'Empirical observed normal envelope; no population false-alarm guarantee',
    'tradeoff':'A more conservative operating point can reduce detection sensitivity',
    'selection':'No clean-evaluation or attack scores enter threshold construction',
}


def envelope_calibrate(scores,seconds_per_row,alarm_runs_per_hour,max_alarm_fraction):
    scores=np.asarray(scores,float)
    if scores.ndim!=2 or not scores.size or np.isinf(scores).any() or not np.isfinite(scores).any(axis=1).all():
        raise ValueError('Each calibration episode needs finite scores; infinities are invalid')
    threshold=float(np.nanmax(scores))
    observed=alarm_statistics(scores,threshold,seconds_per_row)
    assert observed['events']==0 and observed['alarm_fraction']==0
    return {'threshold':threshold,'algorithm':CONTRACT['id'],'construction':CONTRACT['construction'],
        'alarm_runs_per_hour_budget':alarm_runs_per_hour,'max_alarm_fraction':max_alarm_fraction,
        'calibration_zero_events_by_construction':True,
        'zero_event_only_at_this_duration':alarm_runs_per_hour*observed['hours']<1,
        'observed':observed,'interpretation':CONTRACT['scope']}


@contextmanager
def installed_calibrator():
    """Bind one declared callable in this dedicated subprocess, then restore it.

    Both suite qualification and the common Experiment.run use these aliases.
    This is explicit process-local dependency injection, not a score transform.
    A study subprocess uses one immutable policy for all its concurrent cells.
    """
    from setup import run_factory_comparison_v2 as suite
    from sim.runner import engine
    previous=suite.calibrate,engine.calibrate
    suite.calibrate=engine.calibrate=envelope_calibrate
    try:yield
    finally:suite.calibrate,engine.calibrate=previous
