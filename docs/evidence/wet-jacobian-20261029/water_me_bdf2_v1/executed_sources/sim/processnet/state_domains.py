"""Read continuous-state domains declared by an FMI 2 model.

Rejecting an illegal nonlinear trial before FMU evaluation lets CVODE reduce
its internal step. Values are never projected, clipped or written here.
"""
from dataclasses import dataclass
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile


@dataclass(frozen=True)
class StateDomain:
    index: int
    name: str
    minimum: float
    maximum: float


def state_domains(path):
    with zipfile.ZipFile(Path(path)) as archive:
        tree = ET.fromstring(archive.read('modelDescription.xml'))
    variables = list(tree.find('ModelVariables'))
    types = {}
    for item in tree.findall('TypeDefinitions/SimpleType'):
        real = item.find('Real')
        if real is not None:
            types[item.attrib['name']] = real.attrib
    result = []
    derivatives = tree.find('ModelStructure/Derivatives')
    for index, unknown in enumerate(derivatives if derivatives is not None else []):
        derivative = variables[int(unknown.attrib['index'])-1].find('Real')
        state = variables[int(derivative.attrib['derivative'])-1]
        real = state.find('Real')
        attributes = {**types.get(real.get('declaredType'), {}), **real.attrib}
        low = float(attributes.get('min', '-inf'))
        high = float(attributes.get('max', 'inf'))
        if math.isnan(low) or math.isnan(high) or low > high:
            raise ValueError('Invalid FMU state domain: '+state.attrib['name'])
        if math.isfinite(low) or math.isfinite(high):
            result.append(StateDomain(index, state.attrib['name'], low, high))
    return tuple(result)


def first_violation(domains, values):
    for domain in domains:
        value = values[domain.index]
        if not math.isfinite(value) or value < domain.minimum or value > domain.maximum:
            return {'state': domain.name, 'index': domain.index,
                    'value': value if math.isfinite(value) else str(value),
                    'minimum': domain.minimum if math.isfinite(domain.minimum) else None,
                    'maximum': domain.maximum if math.isfinite(domain.maximum) else None}
    return None


def evaluation_domains(path):
    """Finite positive two-sided property domains, excluding zero accumulators.

    One-sided quantity bounds such as cumulative mass >= 0 are not hard RHS
    property domains; tiny signed integration roundoff there is tolerated by
    the model. Applying a strict guard to them stalls a zero-initialized model.
    """
    return tuple(d for d in state_domains(path)
                 if 0 < d.minimum < d.maximum and math.isfinite(d.maximum))
