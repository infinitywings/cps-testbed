"""Source-backed trajectory/timing summary for the audited coupled handoff."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from setup.audit_capping import local,world,seated


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--readback',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    gate=json.loads(a.readback.read_text());m=json.loads((a.folder/'manifest.json').read_text());r=json.loads((a.folder/'result.json').read_text())
    if not gate['passed']:raise ValueError('Passing independent coupled audit required')
    a.output.mkdir(exist_ok=False,parents=True);uid=m['robot_transfer_plan']['target_body_id'];lid=r['capper_claims'][uid[0]][uid]['lid_id'];txs=json.loads((a.folder/'physical_transfers.json').read_text())
    events=json.loads((a.folder/'handling_controller_events.json').read_text());rows=[]
    with gzip.open(a.folder/'trace.jsonl.gz','rt') as stream:
        for line in stream:
            v=json.loads(line);b=v['items'][uid];rows.append([v['sim_s'],*b['position_world_m'],v['contents']['items'][uid][0],v['handling']['state'],v['physical_owners'][uid]])
    with (a.output/'original_body_macro_trace.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['simulation_s','body_x_m','body_y_m','body_z_m','received_liquid_kg','controller_state','physical_owner']);w.writerows(rows)
    start_tick=txs['physical_robot_pick_'+uid]['departed_tick'];end_tick=txs['physical_robot_place_'+uid]['received_tick'];count=0;bad=0;max_rim_error=0.
    with gzip.open(a.folder/'capper_physics_witnesses.jsonl.gz','rt') as stream:
        for line in stream:
            v=json.loads(line)
            tick=round(v['sim_s']*600)
            if v['lane']!=uid[0] or not start_tick<=tick<end_tick:continue
            pair=v['pairs'].get(uid+':'+lid)
            if pair is None:bad+=1;continue
            count+=1;bad+=not seated(pair['body'],pair['lid'],m['package'],m['capper_plan'])
            expected=m['package']['lid_size_m'][2]/2-m['package']['lid_membrane_m'];sx,sy,sz=m['package']['body_size_m']
            points=[local(world([x*sx/2,y*sy/2,sz/2],pair['body']),pair['lid']) for x in (-1,1) for y in (-1,1)]
            max_rim_error=max(max_rim_error,*[abs(v[2]-expected) for v in points])
    state_times={v['to']:v['tick']/600 for v in events};q_record=r['handling']['q502_reservations']['records'][0]
    physical={tx['receiver']:tx['received_tick']/600 for tx in txs.values() if tx['item_id']==uid and tx['received_tick'] is not None}
    out={'case_scope':m['scope'],'body_id':uid,'lid_id':lid,'endpoint_s':r['final_sim_s'],'actual_received_liquid_kg':r['contents']['items'][uid][0],
        'body_count':r['body_count'],'lid_count':sum(len(v) for v in r['lid_ids'].values()),'actual_fill_counts':{L:len(v['completed']) for L,v in r['fillers'].items()},
        'physical_arrivals_s':physical,'control_state_times_s':state_times,'q502_reservation':q_record,
        'q502_claim_after_ready_TTL_s':q_record['claimed_received_tick']/600-q_record['ready_until_tick']/600,
        'actual_robot_lift_m':gate['maximum_robot_lift_m'],'robot_receipt_is_safe_lift_qualification':'Physical ROBOT receipt requires >=100mm actual lift and stable support; early controller grip claim is not that completed handoff.',
        'carry_lid_sample_window_ticks_half_open':[start_tick,end_tick],'carry_lid_expected_samples':round((end_tick-start_tick)/(600*m['plan']['physics_dt_s'])),
        'carry_lid_samples':count,'carry_lid_unseated_samples':int(bad),'maximum_independently_reconstructed_rim_vertical_error_m':max_rim_error,
        'maximum_balance_kg_kg_J':gate['packaging']['filling']['maximum_balance_kg_kg_J'],
        'float32_instrument_reconstruction_error_kg':gate['jaw_sensor_error_kg'],'float64_vs_native_difference_kg':gate['float64_vs_native_instrument_difference_kg'],
        'actual_ROS2_control':False,'Q502_inspection_performed':False,'whole_testbed_qualified':False}
    (a.output/'summary.json').write_text(json.dumps(out,indent=2,allow_nan=False))
    fig,axes=plt.subplots(4,1,figsize=(10.5,8),sharex=True,layout='constrained')
    labels=['World X (m)','World Y (m)','World Z (m)','Received liquid (kg)'];colors=['#176e9c','#49894b','#9e5b16','#246a91']
    for j,ax in enumerate(axes):
        ax.plot([v[0] for v in rows],[v[j+1] for v in rows],color=colors[j],lw=1.8);ax.set_ylabel(labels[j]);ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
        for time,color in [(physical['ROBOT'],'#9163a8'),(physical['Q502'],'#b6452e')]:ax.axvline(time,color=color,ls='--',lw=1)
    axes[0].text(physical['ROBOT']-1,axes[0].get_ylim()[1]*.85,'ROBOT\nqualified receipt',ha='right',color='#704e83',fontsize=9)
    axes[0].text(physical['Q502']-1,axes[0].get_ylim()[1]*.55,'Q502\nsupported receipt',ha='right',color='#a5412d',fontsize=9)
    axes[-1].set_xlabel('Canonical simulation time (s)');axes[-1].set_xlim(0,r['final_sim_s'])
    fig.suptitle(f'Original {uid} / {lid}: external empty body → actual fill/closure → UR10 → Q502\nActual saved 0.1 s trajectory; Q502 inspection and full factory qualification remain pending',fontsize=12)
    fig.savefig(a.output/'original_body_path.png',dpi=170);fig.savefig(a.output/'original_body_path.pdf');plt.close(fig)
    source_names=['manifest.json','result.json','trace.jsonl.gz','physical_transfers.json','handling_controller_events.json','capper_physics_witnesses.jsonl.gz']
    (a.output/'provenance.json').write_text(json.dumps({'source_sha256':{n:hashlib.sha256((a.folder/n).read_bytes()).hexdigest() for n in source_names},
        'readback_sha256':hashlib.sha256(a.readback.read_bytes()).hexdigest(),'scope':out['case_scope']},indent=2))
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
