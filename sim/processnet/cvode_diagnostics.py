"""Read-only SUNDIALS 7 diagnostic queries; no solver controls or state writes."""
from ctypes import POINTER, byref, c_int, c_long, c_void_p
import xml.etree.ElementTree as ET
import zipfile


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
