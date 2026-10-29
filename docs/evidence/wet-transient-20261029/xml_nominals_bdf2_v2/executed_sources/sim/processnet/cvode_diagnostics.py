"""Read-only SUNDIALS 7 diagnostic queries; no solver controls or state writes."""
from ctypes import POINTER, byref, c_int, c_long, c_void_p
import xml.etree.ElementTree as ET
import zipfile
import math


def snapshot(model):
    from fmpy.sundials.libraries import sundials_cvode
    from fmpy.sundials.sundials_types import sunrealtype

    def query(name, types, values):
        fn = getattr(sundials_cvode, name)
        fn.argtypes = [c_void_p, *[POINTER(t) for t in types]]
        fn.restype = c_int
        code = fn(model.solver.cvode_mem, *[byref(v) for v in values])
        if code != 0:
            raise RuntimeError(f'{name} diagnostic query failed: {code}')

    names = ['steps', 'rhs_evaluations', 'linear_setups', 'error_test_failures',
             'last_order', 'current_order', 'initial_step_s', 'last_step_s',
             'current_step_s', 'internal_time_s']
    types = [c_long]*4 + [c_int]*2 + [sunrealtype]*4
    values = [t() for t in types]
    query('CVodeGetIntegratorStats', types, values)
    result = dict(zip(names, [v.value for v in values]))
    values = [c_long(), c_long()]
    query('CVodeGetNonlinSolvStats', [c_long, c_long], values)
    result.update(nonlinear_iterations=values[0].value,
                  nonlinear_convergence_failures=values[1].value,
                  communication_time_s=model.time,
                  state_trial_rejections=model.rejected_trial_count,
                  events=model.events,
                  local_error_vector=None,
                  counter_scope='Since most recent CVodeReInit, not necessarily the full execution',
                  local_error_validity='Not queried; invalid after a negative CVode return')
    values = [c_long()]
    query('CVodeGetNumStabLimOrderReds', [c_long], values)
    result['stability_limit_order_reductions'] = values[0].value
    # The state/nominal ordering is fixed by FMI ModelStructure/Derivatives.
    with zipfile.ZipFile(model.path) as archive:
        tree = ET.fromstring(archive.read('modelDescription.xml'))
    variables = list(tree.find('ModelVariables'))
    states = []
    for i, unknown in enumerate(tree.findall('ModelStructure/Derivatives/Unknown')):
        derivative = variables[int(unknown.attrib['index'])-1].find('Real')
        state = variables[int(derivative.attrib['derivative'])-1]
        states.append({'index': i, 'name': state.attrib['name'],
                       'solver_value': float(model.solver.px[i]),
                       'absolute_tolerance': float(model.solver.npabstol[i]),
                       'observed_nominal': float(model.solver.npabstol[i]/model.tolerance)})
    result['states'] = states
    result['scope'] = 'Numerical diagnostics, not an accepted physical output or root-cause proof'
    return result


def summarize_local_errors(names, weights, errors):
    """CVODE's weighted RMS components, with explicit invalid-data rejection."""
    if not names or len(names)!=len(weights) or len(names)!=len(errors):
        raise ValueError('Local-error vectors must match the nonempty state order')
    if not all(math.isfinite(w) and w>0 for w in weights) or not all(math.isfinite(e) for e in errors):
        raise ValueError('Finite errors and finite positive error weights required')
    products=[w*e for w,e in zip(weights,errors)];norm=math.hypot(*products)
    if not math.isfinite(norm):raise ValueError('Weighted local errors must remain finite')
    rows=[{'index':i,'name':name,'error_weight':w,'estimated_local_error':e,
           'weighted_local_error':v,'squared_error_share':(v/norm)**2 if norm else 0.}
          for i,(name,w,e,v) in enumerate(zip(names,weights,errors,products))]
    return {'weighted_rms':norm/math.sqrt(len(names)),
            'states':sorted(rows,key=lambda r:abs(r['weighted_local_error']),reverse=True)}


def after_successful_return(model, returned_time):
    """Call ONLY immediately after CVodeSolver.step returns without an exception.

    Local error estimates are invalid after a negative CVode return. Caller
    ownership of this sequencing is intentional; this function never advances
    or reinitializes the solver.
    """
    from fmpy.sundials import N_VNew_Serial,N_VDestroy_Serial,NV_DATA_S,N_Vector
    from fmpy.sundials.libraries import sundials_cvode
    record=snapshot(model)
    record['owner_time_before_return_s']=record.pop('communication_time_s')
    record['returned_time_s']=returned_time
    names=[r['name'] for r in record['states']]
    vectors=[]
    try:
        for function in ['CVodeGetErrWeights','CVodeGetEstLocalErrors']:
            vector=N_VNew_Serial(len(names),model.solver.sunctx)
            if not vector:raise MemoryError('Diagnostic vector allocation failed')
            vectors.append(vector)
            fn=getattr(sundials_cvode,function);fn.argtypes=[c_void_p,N_Vector];fn.restype=c_int
            code=fn(model.solver.cvode_mem,vector)
            if code!=0:raise RuntimeError(f'{function} diagnostic query failed: {code}')
        weights=[float(NV_DATA_S(vectors[0])[i]) for i in range(len(names))]
        errors=[float(NV_DATA_S(vectors[1])[i]) for i in range(len(names))]
        record['local_error']=summarize_local_errors(names,weights,errors)
        record['local_error_validity']='Queried immediately after nonnegative CVode return; estimates refer to internal step, which may overshoot returned output time'
        # Interpolated output coordinates are not the internal point of the error estimate.
        record.pop('states')
        return record
    finally:
        for vector in vectors:N_VDestroy_Serial(vector)
