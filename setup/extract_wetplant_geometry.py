"""Extract the wet-plant geometry that the 3D build uses from a compiled native build's parameter XML.

The visual layout must not drift from the simulated plant: every vessel area/height, pipe length/diameter/rise and
pump size is read here from the compiled model, never typed into the Blender script.
"""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

VESSELS=('mix1','mix2','reactor','buffer','receiver')
LINE_PIPES=('waterFeed','stockFeed','toReactor','toBuffer','toReceiver')
HOLD_PIPES=('circulation','equalizer')


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();xml=next((a.build/'runtime').glob('*_init.xml'))
    values={}
    for v in ET.parse(xml).getroot().find('ModelVariables'):
        for c in v:
            if c.get('start') is not None:values[v.get('name')]=c.get('start')
    num=lambda k:float(values[k])
    opt=lambda k:float(values[k]) if k in values else None  # bound parameters (e.g. a fixture's initial mass) carry no start value
    lines=sorted({int(k[5]) for k in values if k.startswith('line[') and k[6]==']'})
    geometry={'source_build':str(a.build.resolve()),'source_xml':xml.name,'source_xml_sha256':hashlib.sha256(xml.read_bytes()).hexdigest(),
        'lines':lines,'supplies':{},'line':{}}
    for s in ['water','stock']:
        geometry['supplies'][s]={'raw':{'cross_area_m2':num(f'{s}.raw.crossArea'),'height_m':num(f'{s}.raw.height'),'initial_mass_kg':num(f'{s}.raw.initialMass')},
            'suction':{'length_m':num(f'{s}.suction.stored.length'),'diameter_m':num(f'{s}.suction.stored.diameter')},
            'pump':{'nominal_volume_flow_m3_s':num(f'{s}.pump.nominalVolumeFlow'),'shutoff_head_m':num(f'{s}.pump.shutoffHead'),'fluid_volume_m3':num(f'{s}.pump.mover.vol.V')},
            'header':{'length_m':num(f'{s}.header.length'),'diameter_m':num(f'{s}.header.diameter'),'rise_m':num(f'{s}.header.rise')},
            'bypass':{'length_m':num(f'{s}.bypass.retained.length'),'diameter_m':num(f'{s}.bypass.diameter'),'rise_m':num(f'{s}.bypass.rise')}}
    for i in lines:
        q=f'line[{i}].';line={'vessels':{},'pipes':{}}
        for n in VESSELS:
            line['vessels'][n]={'cross_area_m2':num(q+n+'.crossArea'),'height_m':num(q+n+'.height'),'initial_mass_kg':opt(q+n+'.initialMass')}
        for n in LINE_PIPES:
            line['pipes'][n]={'length_m':num(q+n+'.retained.length'),'diameter_m':num(q+n+'.diameter'),'rise_m':num(q+n+'.rise'),'metered':True}
        for n in HOLD_PIPES:
            line['pipes'][n]={'length_m':num(q+n+'.length'),'diameter_m':num(q+n+'.diameter'),'rise_m':num(q+n+'.rise'),'metered':False}
        line['pipes']['suction']={'length_m':num(q+'suction.stored.length'),'diameter_m':num(q+'suction.stored.diameter'),'rise_m':num(q+'suction.stored.rise'),'metered':False}
        line['recirculation_pump']={'nominal_volume_flow_m3_s':num(q+'recirculation.nominalVolumeFlow'),'shutoff_head_m':num(q+'recirculation.shutoffHead'),
            'fluid_volume_m3':num(q+'recirculation.mover.vol.V')}
        if q+'waste.crossArea' in values:
            # ProductionLine: reactor bottom drain to a finite waste tank (CIP rinse route).
            line['vessels']['waste']={'cross_area_m2':num(q+'waste.crossArea'),'height_m':num(q+'waste.height'),'initial_mass_kg':opt(q+'waste.initialMass')}
            line['pipes']['toWaste']={'length_m':num(q+'toWaste.retained.length'),'diameter_m':num(q+'toWaste.diameter'),'rise_m':num(q+'toWaste.rise'),'metered':True}
        if q+'fillDrop' in values:
            # FillingLine: two gravity dosing heads from the elevated product receiver down to open nozzles (plan F1).
            for h in ('fillA','fillB'):
                line['pipes'][h]={'length_m':num(q+h+'.retained.length'),'diameter_m':num(q+h+'.diameter'),'rise_m':num(q+h+'.rise'),'metered':True}
            line['fill_drop_m']=num(q+'fillDrop');line['fill_nominal_flow_kg_s']=num(q+'fillFlow')
        geometry['line'][str(i)]=line
    if 'hot.reservoir.crossArea' in values:
        # Legacy CPSProcess.ThermalCircuit utilities (CPSWetThermal): closed water loops; their pipes declare no elevation change.
        geometry['utilities']={c:{'reservoir':{'cross_area_m2':num(f'{c}.reservoir.crossArea'),'height_m':num(f'{c}.reservoir.height'),
                'initial_mass_kg':opt(f'{c}.reservoirMass')},'maximum_power_W':num(f'{c}.maximumPower'),
            'supply':{'length_m':num(f'{c}.supply.length'),'diameter_m':num(f'{c}.supply.diameter'),'rise_m':0.},
            'returns':{'length_m':num(f'{c}.returns[1].length'),'diameter_m':num(f'{c}.returns[1].diameter'),'rise_m':0.},
            'jacket_volume_m3':num(f'{c}.jackets[1].V')} for c in ['hot','cold']}
        geometry['jacket_height_m']=num('jacketHeight')
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(geometry,indent=2)+'\n');print(json.dumps(geometry['line']['1']['pipes'],indent=1))


if __name__=='__main__':main()
