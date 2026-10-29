"""Frozen initial-point RHS repeatability and finite-difference conditioning probe.

This separate diagnostic execution changes trial coordinates only, restores the
initial coordinates after each evaluation, and produces no physical trajectory.
"""
from ctypes import c_double
import math
import xml.etree.ElementTree as ET
import zipfile


def probe(model):
    import numpy as np
    from scipy.linalg import eigvals, svdvals
    from sim.processnet.state_domains import state_domains

    n = model.description.numberOfContinuousStates
    array = c_double*n
    initial = array()
    model.fmu.getContinuousStates(initial, n)
    x = np.array(initial)
    with zipfile.ZipFile(model.path) as archive:
        tree = ET.fromstring(archive.read('modelDescription.xml'))
    variables = list(tree.find('ModelVariables'))
    names = []
    for item in tree.findall('ModelStructure/Derivatives/Unknown'):
        derivative = variables[int(item.attrib['index'])-1].find('Real')
        names.append(variables[int(derivative.attrib['derivative'])-1].attrib['name'])
    domains = {d.index: d for d in state_domains(model.path)}
    scales = np.maximum(np.abs(x), 1.)

    def evaluate(values):
        model.fmu.setTime(0.)
        model.fmu.setContinuousStates(array(*values), n)
        derivatives = array()
        model.fmu.getDerivatives(derivatives, n)
        result = np.array(derivatives)
        if not np.isfinite(result).all():
            raise FloatingPointError('Nonfinite initial-point RHS')
        return result

    try:
        repeats = np.array([evaluate(x) for _ in range(3)])
        baseline = repeats[0]
        matrices = []
        for epsilon in [1e-6, 1e-7]:
            jacobian = np.zeros((n, n))
            for j in range(n):
                delta = epsilon*scales[j]
                domain = domains.get(j)
                if domain and x[j]+delta > domain.maximum:
                    delta = -delta
                if domain and not domain.minimum <= x[j]+delta <= domain.maximum:
                    raise ValueError('No admitted finite-difference trial for '+names[j])
                trial = x.copy(); trial[j] += delta
                jacobian[:, j] = (evaluate(trial)-baseline)/delta
                evaluate(x)  # Restore before evaluating another column.
            # Similarity scaling preserves eigenvalues, reduces arbitrary unit effects.
            scaled = jacobian*scales[np.newaxis, :]/scales[:, np.newaxis]
            spectrum = eigvals(scaled)
            singular = svdvals(scaled)
            largest = sorted(spectrum, key=abs, reverse=True)[:12]
            matrices.append({'epsilon': epsilon, 'scaled_jacobian': scaled.tolist(),
                'largest_eigenvalues': [{'real_per_s':float(z.real),'imag_per_s':float(z.imag)} for z in largest],
                'largest_singular_value_per_s':float(singular[0]),
                'smallest_singular_value_per_s':float(singular[-1])})
        largest = sorted(range(n),key=lambda i:abs(baseline[i]/scales[i]),reverse=True)[:16]
        return {'diagnostic_completed':True, 'time_s':0., 'states':n,
            'initial_states':[{'index':i,'name':name,'value':float(x[i]),'scale':float(scales[i]),
                              'derivative':float(baseline[i])} for i,name in enumerate(names)],
            'repeat_rhs_max_absolute_difference':float(np.max(np.abs(repeats-baseline))),
            'largest_scaled_initial_derivatives':[{'name':names[i],'value':float(x[i]),
                'derivative':float(baseline[i]),'scaled_per_s':float(baseline[i]/scales[i])} for i in largest],
            'finite_difference_probes':matrices,
            'relative_scaled_jacobian_difference':float(np.linalg.norm(np.array(matrices[0]['scaled_jacobian'])-
                np.array(matrices[1]['scaled_jacobian']))/max(np.linalg.norm(matrices[0]['scaled_jacobian']),1e-300)),
            'whole_testbed_qualified':False,
            'scope':'Initial frozen-point forward differences only; not physical trajectory, numerical rank proof, or unique root cause'}
    finally:
        evaluate(x)
