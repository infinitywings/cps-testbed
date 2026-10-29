"""Explicit static XML state-scale policy; runtime FMI nominals remain the default."""
import math
import xml.etree.ElementTree as ET
import zipfile


def declared_state_nominals(path):
    with zipfile.ZipFile(path) as archive:
        tree=ET.fromstring(archive.read('modelDescription.xml'))
    variables=list(tree.find('ModelVariables'))
    types={item.attrib['name']:item.find('Real').attrib
           for item in tree.findall('TypeDefinitions/SimpleType') if item.find('Real') is not None}
    result=[];seen=set()
    for i,unknown in enumerate(tree.findall('ModelStructure/Derivatives/Unknown')):
        try:
            derivative_index=int(unknown.attrib['index'])-1
            if not 0<=derivative_index<len(variables):raise ValueError('Invalid derivative index')
            derivative=variables[derivative_index].find('Real')
            state_index=int(derivative.attrib['derivative'])-1
            if not 0<=state_index<len(variables) or state_index in seen:raise ValueError('Repeated or invalid state index')
            seen.add(state_index);state=variables[state_index];real=state.find('Real')
            attributes={**types.get(real.get('declaredType'),{}),**real.attrib}
            nominal=float(attributes.get('nominal','1'))
            if not math.isfinite(nominal) or nominal<=0:raise ValueError('State nominal must be finite and positive')
        except (KeyError,IndexError,AttributeError) as exc:
            raise ValueError('Invalid FMI derivative/state metadata') from exc
        result.append({'index':i,'name':state.attrib['name'],'nominal':nominal,'unit':attributes.get('unit')})
    return tuple(result)
