"""Check new G0 declarations; passing is not native physical qualification."""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def trapezoid_time(distance,speed,acceleration):
    if min(distance,speed,acceleration)<=0:raise ValueError('Positive motion parameters required')
    return 2*math.sqrt(distance/acceleration) if distance < speed*speed/acceleration else distance/speed+speed/acceleration


def check(d):
    checks=[]
    def need(condition,label):
        if not condition:raise ValueError(label)
        checks.append(label)
    need(d['id']=='material-chain-design-v2','version2 identity')
    p=d['package'];rules=d['mechanical_rules']
    for lane in d['lanes']:
        for a,b in zip(lane['segments'],lane['segments'][1:]):
            need(math.dist(a['out_port'],b['in_port'])<=rules['port_position_tolerance_m'],'connected '+a['id']+' '+b['id'])
        f=next(s for s in lane['segments'] if s['id']=='FILL_'+lane['id'])
        cycle=d['sizing']['fill_cycle'];center=f['stop_at_cell_m'][0];half=p['body_size_m'][0]/2
        enter=f['in_port'][0]+half-center;leave=center-(f['out_port'][0]-half)
        need(abs(enter-cycle['entry_distance_m'])<1e-10,'full-body filler ingress '+lane['id'])
        need(abs(leave-cycle['exit_distance_m'])<1e-10,'full-body filler egress '+lane['id'])
    for out in d['outbound']:
        dock=out['external_dock'];rcv=out['segments'][-1];half=p['body_size_m'][1]/2
        need(math.dist(rcv['out_port'],dock['in_port'])<=rules['port_position_tolerance_m'],'supported external interface '+out['id'])
        for label,key in [('acceptance','accept_center_cell_m'),('retirement','retirement_center_cell_m')]:
            y=dock[key][1]
            need(y-half>out['external_exit_plane_y_m'],'full export before '+label+' '+out['id'])
            need(dock['in_port'][1]+half<=y<=dock['out_port'][1]-half,'body supported at '+label+' '+out['id'])
        need(not dock['internal_retirement'],'no internal scene retirement '+out['id'])
    grip=p['grip_candidate'];mass=p['nominal_sealed_gross_kg']
    available=2*grip['force_per_jaw_N']*grip['minimum_contact_mu']
    required=grip['planning_load_factor']*mass*(9.81+grip['maximum_carry_acceleration_m_s2'])
    need(grip['jaw_opening_m']>grip['body_contact_span_m'],'jaw opening fits body')
    need(available>=required,'candidate friction load arithmetic; not body deformation validation')
    need(d['inspection']['kind']=='robot-loaded closure-retention proof fixture','distinct physical fixture task')
    need(d['material']['species']==['water','passive_T'],'no double counted ingredient-origin species')
    need(d['material']['recipe_feed_bookkeeping_separate_from_species'],'recipe share separate from species')
    edges=d['wet_edges'];adj={}
    for e in edges:
        adj.setdefault(e['from'],set()).add(e['to'])
    def path(a,b):
        todo=[a];seen=set()
        while todo:
            n=todo.pop()
            if n==b:return True
            if n not in seen:seen.add(n);todo.extend(adj.get(n,set()))
        return False
    need(path('RW103','E300') and path('E300','B302') and path('B302','S102'),'real recovered-stock material path')
    for L in ('A','B'):need(path('S102','FILL_'+L),'recovered stock can reach filler '+L)
    need(not any(s['id']=='R3' for s in d['skus']),'no forced low-throughput special SKU')
    need('supplements' in d['phase_route']['supplementary_supply'],'recovery not sized as whole supply')
    c=d['sizing']['fill_cycle']
    travel=sum(trapezoid_time(c[k],c['travel_speed_m_s'],c['acceleration_m_s2']) for k in ('entry_distance_m','exit_distance_m'))
    operation=sum(c[k] for k in ('clamp_close_s','nozzle_lower_s','fill_s','postfill_settle_s','nozzle_raise_s','clamp_open_s'))
    need(abs(travel-c['expected_travel_s'])<1e-9,'full travel time derived')
    need(abs(travel+operation-c['expected_cycle_s'])<1e-9,'filler cycle derived from events')
    need(d['sizing']['robot_service_ideal_kg_h'] is None,'legacy robot rate not silently admitted')
    return {'checks':checks,'count':len(checks),'filler_cycle_s':travel+operation,
            'candidate_friction_force_N':available,'factored_candidate_load_N':required,
            'scope':'static design arithmetic only; no native contact/load/capacity qualification'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    source=ROOT/'configs/design/material_chain_v2.json';d=json.loads(source.read_text())
    result=check(d);result['source_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/'static_check.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='checks'}))


if __name__=='__main__':main()
