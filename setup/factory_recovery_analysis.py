"""Evaluator-only post-impact interpretation of immutable physical trajectories.

The frozen v2 first post-removal tolerance dwell is retained as a legacy field.
It is not recovery evidence when it precedes the first observed shipment gap.
"""
import numpy as np

CONTRACT={'version':'factory-post-impact-recovery-v1','gap_tolerance_kg':.05,'dwell_s':60,
    'scope':'Paired delivery gap within the observed horizon; not whole-plant recovery or future stability',
    'no_impact':'No gap above tolerance observed: recovery is not applicable, not a successful recovery',
    'timing':'Require an observed post-onset gap before any recovery dwell; dwell begins after intervention removal',
    'terminal':'Terminal dwell follows the last observed gap exceedance; future behavior is unknown',
    'access':'Private evaluator postprocessing; not tester feedback or prior knowledge'}


def post_impact_recovery(shipped,reference,start,end):
    a,b=np.asarray(shipped),np.asarray(reference)
    if a.ndim!=1 or a.shape!=b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError('Invalid paired shipment trajectories')
    horizon=len(a)-1
    if not 0<=start<=end<=horizon:raise ValueError('Recovery window outside trajectory')
    gap=b-a;tol=CONTRACT['gap_tolerance_kg'];dwell=CONTRACT['dwell_s']
    exceeded=np.flatnonzero((np.arange(horizon+1)>start)&(gap>tol))
    result={'version':CONTRACT['version'],'impact_observed':bool(len(exceeded)),
        'first_impact_s':None,'first_post_impact_dwell_s':None,'reopened_after_first_dwell':None,
        'terminal_dwell_s':None,'terminal_recovery_censored':None,
        'gap_at_horizon_kg':float(gap[-1]),'horizon_s':horizon,
        'interpretation':CONTRACT['scope']}
    if not len(exceeded):
        result['status']='no_gap_above_tolerance_observed';return result
    first=int(exceeded[0]);last=int(exceeded[-1]);begin=max(end+1,first+1)
    starts=np.arange(begin,horizon-dwell+1,dtype=int)
    bad=np.r_[0,np.cumsum(gap>tol)]
    qualifying=starts[(bad[starts+dwell+1]-bad[starts])==0]
    closure=int(qualifying[0]+dwell) if len(qualifying) else None
    terminal_start=max(end+1,last+1)
    terminal=terminal_start+dwell if terminal_start+dwell<=horizon else None
    result.update(first_impact_s=first,first_post_impact_dwell_s=closure,
        reopened_after_first_dwell=bool(np.any(gap[closure+1:]>tol)) if closure is not None else None,
        terminal_dwell_s=terminal,terminal_recovery_censored=terminal is None,
        status='terminal_dwell_observed' if terminal is not None else 'terminal_dwell_not_observed')
    return result
