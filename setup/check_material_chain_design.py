"""Static geometry/accounting checks and drawing for the material-chain proposal.

This is not a simulator, commissioning test, IK solver or capacity experiment.
All checks concern the declared design; native contact/controls remain unqualified.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(d):
    checks = []
    def require(condition, name):
        if not condition:
            raise ValueError(name)
        checks.append(name)
    def distance(a, b):
        return math.sqrt(sum((x-y)**2 for x, y in zip(a, b)))
    p = d['package']; rules = d['mechanical_rules']
    require(d['status'] == 'design_only_not_runtime_qualified', 'design status is explicit')
    require(not p['internal_create'] and not p['internal_pose_reset'], 'no internal creation/pose reset')
    volume = math.prod(p['inner_size_m']) * d['material']['water_like_density_kg_m3']
    require(abs(volume-p['geometric_liquid_capacity_kg']) < 1e-10, 'geometric liquid capacity')
    require(p['contents_target_kg'] < p['operating_high_high_kg'] < volume, 'target, operating trip and physical overflow differ')
    require(abs(p['contents_target_kg']+p['body_tare_kg']+p['lid_tare_kg']-p['nominal_sealed_gross_kg']) < 1e-10, 'assembly mass')
    require(abs(d['frame']['deck_z_m']+p['body_size_m'][2]/2-d['frame']['package_root_z_m']) < 1e-10, 'root center above support')
    segment_ids = set()
    for lane in d['lanes']:
        for seg in lane['segments']:
            require(seg['id'] not in segment_ids, 'unique segment '+seg['id'])
            segment_ids.add(seg['id'])
            length = distance(seg['in_port'], seg['out_port'])
            require(seg['in_port'][0] > seg['out_port'][0], 'infeed flow direction '+seg['id'])
            require(abs(seg['deck_z_m']-d['frame']['deck_z_m']) <= rules['deck_step_tolerance_m'], 'deck height '+seg['id'])
            require(length >= seg['capacity_packages']*rules['minimum_package_pitch_m'], 'declared pitch capacity '+seg['id'])
            require(seg['width_m'] >= p['body_size_m'][1]+0.05, 'lateral package clearance '+seg['id'])
            require(seg['out_port'][0]+p['body_size_m'][0]/2 <= seg['stop_at_cell_m'][0] <= seg['in_port'][0]-p['body_size_m'][0]/2, 'stop pose fully supported '+seg['id'])
        for left, right in zip(lane['segments'], lane['segments'][1:]):
            require(distance(left['out_port'],right['in_port']) <= rules['port_position_tolerance_m'], 'connected ports '+left['id']+' to '+right['id'])
            require(left['flow_axis'] == right['flow_axis'], 'aligned tangents '+left['id'])
        require(len(lane['handoffs']) == len(lane['segments'])-1, 'all lane boundaries have contracts '+lane['id'])
        pick = lane['pickup']; half_x=p['body_size_m'][0]/2
        require(abs(pick['root_pose_cell_m'][0]-half_x-pick['index_stopper_x_m']) < 1e-10, 'pickup stopper contact geometry '+lane['id'])
        require(pick['belt_end_x_m'] < pick['independent_retainer_x_m'] < pick['index_stopper_x_m'], 'passive end retention '+lane['id'])
        ext = lane['external_source']; x=ext['admission_position_cell_m'][0]
        require(ext['support_extent_x_m'][0]+half_x < x < ext['support_extent_x_m'][1]-half_x, 'external birth fully supported '+lane['id'])
        require(abs(ext['factory_entry_plane_x_m']-lane['segments'][0]['in_port'][0]) < 1e-10, 'explicit factory inlet '+lane['id'])
    for out in d['outbound']:
        a,b=out['segments']
        require(distance(a['out_port'],b['in_port']) <= rules['port_position_tolerance_m'], 'outfeed joins actual receiver '+out['id'])
        require(b['out_port'][1] == out['external_exit_plane_y_m'], 'receiver ends at declared external exit '+out['id'])
        for seg in out['segments']:
            require(seg['in_port'][1] < seg['out_port'][1], 'outfeed direction '+seg['id'])
            require(distance(seg['in_port'],seg['out_port'])+1e-10 >= seg['capacity_packages']*rules['minimum_package_pitch_m'], 'outbound pitch capacity '+seg['id'])
            require(seg['id'] not in segment_ids, 'unique segment '+seg['id'])
            segment_ids.add(seg['id'])
    wet_ids={n['id'] for n in d['wet_nodes']}
    require(len(wet_ids) == len(d['wet_nodes']), 'unique wet component IDs')
    known=wet_ids|segment_ids|{'EXTERNAL_NONPRODUCT_WATER'}
    for edge in d['wet_edges']:
        require(edge['from'] in known and edge['to'] in known, 'wet edge resolves '+edge['from']+' to '+edge['to'])
        require(edge['same_transfer_debit_credit'], 'paired material settlement '+edge['from']+' to '+edge['to'])
    require(not any(e['from'] == 'B302' and e['to'] in {'FEED_B_A','FEED_B_B','M_A','M_B','D_B'} for e in d['wet_edges']), 'R3 is not ingredient B or normal dose-head top-up')
    require(any(e['from']=='B302' and e['to']=='FILL_B' and e.get('to_port')=='R3_nozzle' for e in d['wet_edges']), 'phase product reaches real B filler via dedicated nozzle')
    require(d['phase_route']['B302_capacity_kg'] > d['phase_route']['minimum_B302_inventory_to_schedule_fill_kg'] > p['contents_target_kg'], 'R3 finite reserve includes candidate priming allowance')
    sizing=d['sizing']; kg=p['contents_target_kg']
    for demand_key, interval_key in [('reference_demand_kg_h','reference_order_interval_per_line_s'),('high_load_target_kg_h','high_load_order_interval_per_line_s')]:
        require(abs(2*kg*3600/sizing[interval_key]-sizing[demand_key]) < 1e-10, 'order-unit capacity arithmetic '+demand_key)
    require(abs(3600*kg/sizing['robot_cycle_assumption_s']-sizing['robot_service_ideal_kg_h']) < 1e-10, 'robot capacity arithmetic only')
    require(not d['inspection']['controller_reads_private_good_flag'], 'inspection does not read private oracle')
    require(d['reference_campaign']['available_empty_packages'] >= d['reference_campaign']['high_load_required_packages'], 'dry stock covers declared high-load order count before rejects')
    campaign=d['reference_campaign'];horizon=campaign['planned_horizon_s']
    for key,expected in [('reference_order_interval_per_line_s','nominal_required_packages'),('high_load_order_interval_per_line_s','high_load_required_packages')]:
        interval=d['sizing'][key];offset=interval*campaign['line_B_order_offset_fraction_of_interval']
        actual=sum(sum(1 for k in range(math.ceil(horizon/interval)+1) if start+k*interval<horizon) for start in (0,offset))
        require(actual==campaign[expected], 'finite staggered order count '+expected)
    require(campaign['R3_orders_per_9000s']==1 and campaign['R3_contents_total_kg']==1, 'phase SKU has a separate bounded order budget')
    for lane in d['lanes']:
        require(lane['external_source']['stock_units'] == lane['lid_supply']['total_stock_units'], 'matched finite body and lid budget '+lane['id'])
    adjacency={}
    for edge in d['wet_edges']:
        adjacency.setdefault(edge['from'],set()).add(edge['to'])
    def reachable(start, targets):
        todo=[start]; seen=set()
        while todo:
            node=todo.pop()
            if node in targets:return True
            if node not in seen:
                seen.add(node);todo.extend(adjacency.get(node,set()))
        return False
    for node in wet_ids-{'HOT','COLD','CIP601','WASTE602'}:
        require(reachable(node,{'FILL_A','FILL_B','EXTERNAL_NONPRODUCT_WATER'}), 'wet material has a receiver path '+node)
    require(all(q['kind']=='static' or q['kind'].startswith('future_') for q in d['qualification_plan']), 'future physical gates are not marked passed')
    return checks


def draw(d, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle, FancyArrowPatch
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9})
    fig=plt.figure(figsize=(15,10.5), facecolor='#f5f7fb')
    ax=fig.add_axes([.065,.13,.88,.78]); ax.set_facecolor('white')
    colors={'A':'#d28a20','B':'#297bb2','GOOD':'#278166','REJECT':'#b34d59'}
    for lane in d['lanes']:
        y=lane['y_m']; c=colors[lane['id']]
        for seg in lane['segments']:
            lo,hi=seg['out_port'][0],seg['in_port'][0]
            ax.add_patch(Rectangle((lo,y-.12),hi-lo,.24,facecolor=c,alpha=.33,edgecolor=c,linewidth=1.5))
            ax.text((lo+hi)/2,y,seg['id'].split('_')[0],ha='center',va='center',fontsize=7.5)
        ax.annotate('',xy=(.52,y-.18),xytext=(4.4,y-.18),arrowprops={'arrowstyle':'->','color':c,'lw':1.5})
        ax.add_patch(Rectangle((4.4,y-.12),.3,.24,facecolor='#cbd1d9',edgecolor='#555',hatch='///'))
        ax.text(4.55,y+.18,'External inlet',ha='center',va='center',fontsize=7.5)
        pick=lane['pickup']['root_pose_cell_m']
        ax.add_patch(Rectangle((pick[0]-.08,y-.06),.16,.12,facecolor=c,edgecolor='black'))
        ax.text(.19,y-.02,'Pick '+lane['id'],ha='right',va='center',fontsize=8)
        mag=lane['lid_supply']['anchor_cell_m']
        ax.add_patch(Rectangle((mag[0]-.16,mag[1]-.1),.32,.2,facecolor='#ccd5df',edgecolor='#596777'))
        ax.text(mag[0],mag[1],'Lids '+lane['id'],ha='center',va='center',fontsize=7)
        ax.annotate('',xy=(2.6,y+.12*(1 if lane['id']=='A' else -1)),xytext=mag[:2],arrowprops={'arrowstyle':'->','color':'#596777','lw':1})
        pts=lane['local_reject']['route_cell_m']; ax.plot([p[0] for p in pts],[p[1] for p in pts],color='#b34d59',lw=5,alpha=.5)
        rc=lane['local_reject']['receiving_center_cell_m'];ax.add_patch(Rectangle((rc[0]-.16,rc[1]-.16),.32,.32,facecolor='#ecced2',edgecolor='#b34d59'))
        ax.text(rc[0],rc[1],'Local\nreject',ha='center',va='center',fontsize=7)
    ax.add_patch(Circle((0,0),.18,facecolor='#737d8d',edgecolor='#263444'));ax.text(0,.28,'UR10',ha='center',weight='bold')
    rp=d['robot']; q=rp['inspection_cell_m'];ax.add_patch(Rectangle((q[0]-.125,q[1]-.125),.25,.25,facecolor='#baafe1',edgecolor='#66588e'))
    ax.text(q[0]+.19,q[1], 'Q502\nFinal check',va='center',fontsize=8)
    for key in ('pickup_A_cell_m','pickup_B_cell_m','good_place_cell_m','reject_place_cell_m'):
        pt=rp[key];ax.add_patch(FancyArrowPatch(pt[:2],q[:2],arrowstyle='<->',connectionstyle='arc3,rad=.16',linestyle='--',color='#6e5c96',mutation_scale=8))
    for out in d['outbound']:
        x=out['x_m'];c=colors[out['id']]
        for s in out['segments']:
            yi,yo=s['in_port'][1],s['out_port'][1];ax.add_patch(Rectangle((x-.12,yi),.24,yo-yi,facecolor=c,alpha=.28,edgecolor=c,linewidth=1.5))
        ax.annotate('',xy=(x,2.53),xytext=(x,.53),arrowprops={'arrowstyle':'->','lw':1.8,'color':c})
        ax.text(x,2.69,out['id']+'\nexit',ha='center',fontsize=7.5,color=c)
    hidden={'FEED_W_A','FEED_B_A','FEED_W_B','FEED_B_B','D_A','D_B'}
    pos={n['id']:n['plan_xy_m'] for n in d['wet_nodes']}
    for node in d['wet_nodes']:
        x,y=node['plan_xy_m']; color='#d9e8ed' if node['id'] not in ('E300','C301','B302','TR303','COND304') else '#c6e4de'
        r=.13 if node['id'] in hidden else .22
        shape=Circle((x,y),r,facecolor=color,edgecolor='#40666f',lw=1.2)
        shape.set_gid(node['id']);ax.add_patch(shape)
        ax.text(x,y,node['id'].replace('FEED_W_','W_').replace('FEED_B_','B_'),ha='center',va='center',fontsize=6.8 if node['id'] in hidden else 8)
    for line in ('A','B'):
        for a,b in [('FEED_W_'+line,'M_'+line),('FEED_B_'+line,'M_'+line),('M_'+line,'R_'+line),('R_'+line,'BUF_'+line),('BUF_'+line,'D_'+line)]:
            ax.annotate('',xy=pos[b],xytext=pos[a],arrowprops={'arrowstyle':'->','lw':1.2,'color':colors[line],'shrinkA':11,'shrinkB':11})
        dst=[3.15,next(l['y_m'] for l in d['lanes'] if l['id']==line)]
        ax.plot([pos['D_'+line][0],3.15,3.15],[pos['D_'+line][1],pos['D_'+line][1],dst[1]],color=colors[line],lw=1.2)
    for a,b in [('TR303','E300'),('E300','C301'),('E300','B302'),('C301','COND304')]:
        ax.annotate('',xy=pos[b],xytext=pos[a],arrowprops={'arrowstyle':'->','color':'#258672','lw':1.3,'shrinkA':12,'shrinkB':12})
    ax.plot([3.55,3.15,3.15],[-1.4,-1.4,-.75],color='#258672',lw=1.7);ax.text(3.14,-1.67,'Dedicated\nR3 head',ha='right',fontsize=7,color='#258672')
    ax.text(5.0,3.3,'WET PROCESS SKIDS  |  M: blend  R: thermal  BUF: product buffer',ha='center',color='#40666f',fontsize=9)
    ax.text(5.4,-2.9,'R3 phase route: finite product/condensate receivers; new qualification required',ha='center',fontsize=8,color='#258672')
    ax.set(xlim=(-1.0,8.9),ylim=(-3.2,4.7),xlabel='Cell x [m]',ylabel='Cell y [m]')
    ax.set_aspect('equal');ax.grid(alpha=.15)
    fig.text(.065,.96,'Continuous material chain | proposed layout',fontsize=21,weight='bold',color='#1b2f49')
    fig.text(.065,.928,'Top view. Conveyor interfaces meet at declared ports; robot transfers are dashed. No internal package spawning.',fontsize=11,color='#44546a')
    fig.text(.065,.07,'Design only — not a native simulation screenshot or verified CAD. Deck: cell z=0.12 m; world deck z=0.80 m.\n1 kg contents + 0.10 kg dry packaging. Collision, cap contact, load and throughput remain to be qualified.',fontsize=10,color='#44546a')
    output.mkdir(parents=True,exist_ok=True)
    fig.savefig(output/'material_chain_layout_v1.png',dpi=155,facecolor=fig.get_facecolor())
    fig.savefig(ROOT/'docs/scenarios/figures/material_chain_layout_v1.svg',facecolor=fig.get_facecolor())
    for artist in [*ax.texts,*ax.patches,*ax.lines]:
        artist.set_clip_on(True);artist.set_clip_path(ax.patch)
        arrow=getattr(artist,'arrow_patch',None)
        if arrow is not None:arrow.set_clip_on(True);arrow.set_clip_path(ax.patch)
        if artist.get_gid() in {'E300','C301','TR303','COND304'}:
            artist.set_visible(False)
        if getattr(artist,'get_text',lambda:'' )() in {'E300','C301','TR303','COND304'}:
            artist.set_visible(False)
    ax.set(xlim=(-.9,5.1),ylim=(-1.8,2.9))
    fig.set_size_inches(15,10.5)
    fig.texts[0].set_text('Physical packaging path | proposed layout')
    fig.texts[1].set_text('One persistent container: external inlet → fill → cap → weigh → accumulation → robot → finite receiving section.')
    fig.savefig(output/'material_chain_packaging_v1.png',dpi=155,facecolor=fig.get_facecolor())
    fig.savefig(ROOT/'docs/scenarios/figures/material_chain_packaging_v1.svg',facecolor=fig.get_facecolor())
    for name in ('material_chain_layout_v1.svg','material_chain_packaging_v1.svg'):
        path=ROOT/'docs/scenarios/figures'/name
        path.write_text('\n'.join(line.rstrip() for line in path.read_text(encoding='utf-8').splitlines())+'\n',encoding='utf-8')
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();path=ROOT/'configs/design/material_chain_v1.json'
    d=json.loads(path.read_text(encoding='utf-8'));checks=check(d)
    a.output.mkdir(parents=True,exist_ok=False)
    (ROOT/'docs/scenarios/figures').mkdir(parents=True,exist_ok=True)
    draw(d,a.output)
    report=dict(passed=True,checks=checks,check_count=len(checks),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),scope='Static design consistency only; no experiments or native runtime acceptance',unverified=['collision-free IK','actual support/contact transfer','cap feed/latch','dynamic filling mass update','sustained capacity','CIP routes','repeated R3 production','service/native equivalence'])
    (a.output/'static_design_check.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='checks'}))


if __name__=='__main__':main()
