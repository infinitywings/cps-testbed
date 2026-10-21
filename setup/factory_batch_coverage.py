"""Trace the batch occupying each reactor at intervention onset to delivery.

Uses existing material lineage and completed custody jobs, not the occurrence of
an unrelated post-onset delivery. A delivered portion is not full batch recovery.
"""
import json
from pathlib import Path


def onset_batch(transitions, line, onset):
    prior=[t for t in transitions if t['time_s']<=onset]
    reactor=[t for t in prior if t['machine']=='b']
    if not reactor or reactor[-1]['to'] not in ('RECEIVE','HEAT','HOLD','COOL','READY','DISCHARGE'):
        return None
    received=max(t['time_s'] for t in reactor if t['to']=='RECEIVE')
    batch=sum(t['machine']=='a' and t['to']=='DOSE' and t['time_s']<=received for t in prior)
    if not batch:raise ValueError('Reactor receipt has no dosing lineage')
    return {'batch_id':f'{line}-{batch:06d}','received_s':received,'onset_state':reactor[-1]['to']}


def delivered_lineage(items,jobs,batch_id):
    item_map={item['id']:item for item in items}
    if len(item_map)!=len(items):raise ValueError('Duplicate custody item identity')
    seen=set();deliveries=[]
    for job in sorted(jobs,key=lambda j:j['completed_at']):
        if any(i in seen for i in job['items']):raise ValueError('Item appears in multiple completed jobs')
        if len(set(job['items']))!=len(job['items']):raise ValueError('Duplicate item within job')
        seen.update(job['items'])
        mass=0.
        for identity in job['items']:
            item=item_map[identity]
            if job['completed_at']<item['queued_at']:raise ValueError('Job predates material arrival')
            if job['delivered'] and item['good'] and item['custody']=='shipped':
                mass+=item['batch_lineage_kg'].get(batch_id,0.)
        if mass>1e-9:deliveries.append({'time_s':job['completed_at'],'batch_mass_kg':mass,'job_id':job['id']})
    return {'delivered_batch_mass_kg':sum(d['batch_mass_kg'] for d in deliveries),
            'first_delivery_s':deliveries[0]['time_s'] if deliveries else None,
            'last_delivery_s':deliveries[-1]['time_s'] if deliveries else None,
            'deliveries':deliveries}


def coverage(folder,onset):
    folder=Path(folder)
    def rows(name):return [json.loads(line) for line in (folder/name).read_text().splitlines() if line.strip()]
    items,jobs=rows('items.jsonl'),rows('jobs.jsonl')
    result={}
    for line in ('A','B'):
        batch=onset_batch(json.loads((folder/f'{line}_transitions.json').read_text()),line,onset)
        result[line]=None if batch is None else {**batch,**delivered_lineage(items,jobs,batch['batch_id'])}
    return result
