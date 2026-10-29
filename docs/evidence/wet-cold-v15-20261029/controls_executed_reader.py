"""Independent full-horizon raw CSV audit for cold commissioning of the wet graph.

This never accepts thermal product or qualifies the whole factory. Per-component
stocks are reconstructed independently of the producer's total* outputs.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('build', type=Path)
    p.add_argument('--plan', type=Path, default=Path('configs/design/wet_production_cold_admission_v1.json'))
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    reader = Path(__file__).read_bytes()
    (a.output/'executed_reader.py').write_bytes(reader)
    (a.output/'plan.json').write_bytes(a.plan.read_bytes())
    plan = json.loads(a.plan.read_text())
    if not (a.build/'manifest.json').exists():
        receipt=a.build.with_name(a.build.name+'_bounded_receipt.json')
        ownership=json.loads(receipt.read_text()) if receipt.is_file() else None
        if ownership is not None:(a.output/'ownership_receipt.json').write_bytes(receipt.read_bytes())
        sources_match = ownership is not None and bool(ownership.get('source_sha256')) and all((a.build/Path(n).name).is_file()
            and sha(a.build/Path(n).name)==h for n,h in ownership['source_sha256'].items())
        result={'passed':False,'outcome':'inconclusive_incomplete_producer','whole_testbed_qualified':False,
                'thermal_product_qualified':False,'scope':plan['scope'],
                'checks':{'producer_complete':False,'ownership_terminal':ownership is not None
                    and ownership['status'] in ['terminal','wall_budget_exhausted'],
                    'frozen_sources_match_receipt':sources_match},
                'producer_status':ownership['status'] if ownership else 'unknown_interruption',
                'receiver_gains':None,'max_residuals_kg_kg_J':None,
                'reason':'No completed native producer manifest; physical endpoints are unknown, not zero.',
                'reader_source_sha256':hashlib.sha256(reader).hexdigest()}
        (a.output/'readback.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2));raise SystemExit(1)
    manifest_bytes = (a.build/'manifest.json').read_bytes()
    (a.output/'producer_manifest.json').write_bytes(manifest_bytes)
    m = json.loads(manifest_bytes)
    receipt=a.build.with_name(a.build.name+'_bounded_receipt.json')
    ownership=json.loads(receipt.read_text()) if receipt.is_file() else None
    if ownership is not None:(a.output/'ownership_receipt.json').write_bytes(receipt.read_bytes())
    checks = {'producer_complete': m['passed'], 'correct_model': m['model'] == plan['model'],
              'ownership_terminal':ownership is not None and ownership.get('status') in ['terminal','wall_budget_exhausted'],
              'frozen_sources': bool(m['extra_source_sha256']) and all((a.build/name).is_file()
                  and sha(a.build/name) == digest for name, digest in m['extra_source_sha256'].items())
              and (a.build/'CPSProcess.mo').is_file() and sha(a.build/'CPSProcess.mo') == m['source_sha256']}
    if not m['passed']:
        result = {'passed': False, 'checks': checks, 'outcome': 'inconclusive_incomplete_producer'
                    if ownership is not None and ownership.get('status')=='wall_budget_exhausted'
                    else 'inconclusive_implementation_failure',
                  'whole_testbed_qualified': False,'thermal_product_qualified':False,'scope':plan['scope'],
                  'receiver_gains':None,'max_residuals_kg_kg_J':None,
                  'reason':'Producer did not complete; partial CSV and missing compiler log cannot establish physical endpoints.',
                  'producer_manifest_sha256': sha(a.build/'manifest.json'),
                  'reader_source_sha256':hashlib.sha256(reader).hexdigest()}
        (a.output/'readback.json').write_text(json.dumps(result, indent=2)+'\n')
        print(json.dumps(result));raise SystemExit(1)
    checks['owned_successful_exit']=ownership is not None and ownership.get('status')=='terminal' and ownership.get('exit_code')==0
    log_path=a.build/'compiler.log'
    log=log_path.read_text() if log_path.is_file() else ''
    log_tolerance=re.search(r'tolerance = ([0-9.eE+-]+)',log)
    setup=a.build/(m['model']+'_init.xml')
    if not setup.is_file():setup=a.build/'retained_runtime'/setup.name
    experiment=ET.parse(setup).getroot().find('DefaultExperiment') if setup.is_file() else None
    xml_tolerance=float(experiment.attrib['tolerance']) if experiment is not None else None
    tolerances=([float(log_tolerance[1])] if log_tolerance else [])+([xml_tolerance] if xml_tolerance is not None else [])
    checks['actual_solver_tolerance']=bool(tolerances) and all(t==plan['solver_tolerance'] for t in tolerances)
    if m.get('export_mode')=='retained_exact_executable_solver_control':
        checks['retained_binary_setup_identity']=(ownership is not None and
            ownership.get('base_binary_and_setup_unchanged') is True and
            (a.build/m['model']).is_file() and setup.is_file() and
            sha(a.build/m['model'])==ownership.get('base_executable_sha256') and
            sha(setup)==ownership.get('base_setup_sha256'))
        checks['retained_horizon']=experiment is not None and float(experiment.attrib['stopTime'])==plan['end_s']
    data = a.build/m['artifact']
    before = sha(data)
    checks['artifact_matches_producer'] = before == m['artifact_sha256']
    supplies = ['water', 'stock']
    supply_nodes = ['raw', 'pump', 'header', 'bypass']
    lanes = ['A', 'B']
    lane_nodes = ['mix1','mix2','recirculation','circulation','equalizer','waterFeed','stockFeed',
                  'toReactor','toBuffer','toReceiver','reactor','buffer','receiver']
    nodes = [f'{s}.{n}' for s in supplies for n in supply_nodes]+[f'{s}.{n}' for s in lanes for n in lane_nodes]
    mechanics = [f'{s}.{n}.mechanicalExchange' for s in supplies for n in ['raw','header','bypass']]
    mechanics += [f'{s}.{n}.mechanicalExchange' for s in lanes for n in lane_nodes if n!='recirculation']
    pumps = ['water.pump','stock.pump','A.recirculation','B.recirculation']
    # Explicit, preregistered topology extension. Never silently drop new stocks.
    suction_nodes = plan.get('additional_primary_nodes',[])
    nodes += suction_nodes
    mechanics += [n+'.mechanicalExchange' for n in suction_nodes]
    tanks = {**{f'{s}.raw':1.2 for s in supplies}, **{f'{s}.{n}':height for s in lanes
              for n,height in [('mix1',1),('mix2',1),('reactor',1),('buffer',.8),('receiver',1)]}}
    checks.update(finite_primary_values=True, finite_positive_stocks=True, physical_tracer_bounds=True,
                  geometric_capacity=True, temperature_envelope=True, canonical_clock=True,
                  commanded_material_sequence=True, mixing_gate=True, actual_material_transfers=True)
    initial = last = None
    max_residual = [0.,0.,0.]
    max_total_difference = [0.,0.,0.]
    transitions = {s:[] for s in lanes}
    last_phase = {s:-1 for s in lanes}
    required_times = set()
    count = 0
    min_mass = math.inf
    with data.open(newline='') as stream:
        for count,row in enumerate(csv.DictReader(stream),1):
            v = {k:float(x) for k,x in row.items() if x}
            t = v['time']
            total = [sum(v[f'{n}.{field}'] for n in nodes) for field in ['mass','tracerMass','energy']]
            mechanical = sum(v[n] for n in mechanics)
            work = sum(v[f'{n}.work'] for n in pumps)
            checks['finite_primary_values'] &= all(math.isfinite(x) for x in [t,*total,mechanical,work])
            if initial is None:
                initial = (v,total,mechanical,work)
            iv,it,im,iw = initial
            corrected = [total[0]-it[0], total[1]-it[1],total[2]-it[2]-(mechanical-im)-(work-iw)]
            max_residual = [max(o,abs(n)) for o,n in zip(max_residual,corrected)]
            producer_total = [v['totalMass'],v['totalTracer'],v['totalEnergy']]
            max_total_difference = [max(o,abs(x-y)) for o,x,y in zip(max_total_difference,total,producer_total)]
            checks['canonical_clock'] &= (last is None or t>=last['time']-1e-10) and -1e-10<=t<=plan['end_s']+1e-7
            if abs(t-round(t*10)/10)<1e-8:required_times.add(round(t*10))
            for n in nodes:
                mass,trace,energy = [v[f'{n}.{f}'] for f in ['mass','tracerMass','energy']]
                min_mass = min(min_mass,mass)
                checks['finite_positive_stocks'] &= all(math.isfinite(x) for x in [mass,trace,energy]) and mass>=plan['minimum_inventory_kg']
                checks['physical_tracer_bounds'] &= -1e-12<=trace<=mass*2.1e-6+1e-12
            for n,height in tanks.items():
                checks['geometric_capacity'] &= 0<v[n+'.level']<=height
                checks['temperature_envelope'] &= 293.15<=v[n+'.temperature']<=plan['maximum_temperature_K']
            for s in lanes:
                phase = round(v[s+'.phase'])
                if phase!=last_phase[s]:
                    transitions[s].append({'time_s':t,'phase':phase})
                    checks['commanded_material_sequence'] &= phase==last_phase[s]+1
                    last_phase[s] = phase
                checks['commanded_material_sequence'] &= v[s+'.waterFeed.command']==float(phase==1) and v[s+'.stockFeed.command']==float(phase==2)
                if phase==4 and (last is None or round(last[s+'.phase'])!=4):
                    checks['mixing_gate'] &= abs(v[s+'.mix1.fraction']-v[s+'.mix2.fraction'])<=plan['maximum_mix_fraction_spread_at_transfer']
            last = v
    checks['canonical_clock'] &= abs(initial[0]['time'])<1e-8 and abs(last['time']-plan['end_s'])<1e-7 and len(required_times)==round(plan['end_s']*10)+1
    limits = [plan[k] for k in ['mass_residual_tolerance_kg','tracer_residual_tolerance_kg','energy_residual_tolerance_J']]
    checks['global_mass_tracer_declared_energy'] = all(v<=limit for v,limit in zip(max_residual,limits))
    checks['independent_totals_match_producer'] = all(v<=limit for v,limit in zip(max_total_difference,[1e-8,1e-14,.01]))
    gains = {s:{field:last[f'{s}.receiver.{field}']-initial[0][f'{s}.receiver.{field}'] for field in ['mass','tracerMass']} for s in lanes}
    iv = initial[0]
    checks['no_preloaded_downstream_product'] = all(abs(iv[n+'.tracerMass'])<=1e-12
        for n in nodes if not n.startswith('stock.'))
    checks['finite_raw_receipts'] = abs(iv['water.raw.mass']-150)<=1e-6 and abs(iv['stock.raw.mass']-100)<=1e-6
    for s in lanes:
        checks['actual_material_transfers'] &= (last_phase[s]>=4 and gains[s]['mass']>=plan['minimum_receiver_gain_kg_per_lane']
            and gains[s]['tracerMass']>=plan['minimum_receiver_tracer_gain_kg_per_lane']
            and all(last[f'{s}.{n}.transferredMass']>=5 for n in ['toReactor','toBuffer','toReceiver']))
    checks['source_snapshot_unchanged'] = sha(data)==before and (a.build/'manifest.json').read_bytes()==manifest_bytes
    checks['reader_unchanged'] = Path(__file__).read_bytes()==reader
    result = {'passed':all(checks.values()),'scope':plan['scope'],'whole_testbed_qualified':False,
              'thermal_product_qualified':False,'checks':checks,'rows':count,'common_times':len(required_times),
              'max_residuals_kg_kg_J':max_residual,'minimum_component_mass_kg':min_mass,
              'max_reconstructed_total_difference_kg_kg_J':max_total_difference,'receiver_gains':gains,
              'phase_transitions':transitions,'native_artifact_sha256':before,
              'reader_source_sha256':hashlib.sha256(reader).hexdigest(),'plan_sha256':sha(a.plan),
              'producer_manifest_sha256':hashlib.sha256(manifest_bytes).hexdigest()}
    (a.output/'readback.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()
