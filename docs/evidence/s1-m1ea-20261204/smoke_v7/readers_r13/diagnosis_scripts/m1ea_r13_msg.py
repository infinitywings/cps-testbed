"""Diagnose sequenced_receiver_binding_precedes_physical_Q_departure on a stored run (replicates audit_robot_cycle)."""
import json, sys
from pathlib import Path
F = Path(sys.argv[1])
def load(n): return json.loads((F / n).read_bytes().decode('utf-8-sig'))
m, r, txs = load('manifest.json'), load('result.json'), load('physical_transfers.json')
op = m['outbound_plan']
uids = sorted({tx['item_id'] for tx in txs.values() if tx['sender'] == 'ROBOT' or tx['receiver'] == 'ROBOT'})
print('uids', uids)
messages = load('outbound_message_events.json')
sequence = 0; cache = {}; bindings = {u: [] for u in uids}; fails = []
for n, event in enumerate(messages):
    request, reply = event['request'], event['reply']; seq = request['sequence']; payload = request['payload']; uid = payload['item_id']
    refused = request['operation'] == 'reserve_original_body' and reply.get('accepted') is False and reply.get('reason') == 'dock_full'
    c1 = event['layer'] == 'reported_control_bus_not_physical_custody' and (reply.get('accepted') is True or refused) and reply.get('sequence') == seq and reply.get('epoch') == request['epoch']
    c2 = 0 <= event['tick'] - payload['tick'] < round(op['ready_validity_s'] * 600)
    c3 = uid in uids
    if not (c1 and c2 and c3):
        fails.append((n, request['operation'], uid, seq, 'layer/reply' if not c1 else '', 'age=%s' % (event['tick'] - payload['tick']) if not c2 else '', 'uid not handled' if not c3 else ''))
    if seq in cache:
        if cache[seq] != (request, reply): fails.append((n, 'cache mismatch', seq))
        continue
    if seq != sequence + 1: fails.append((n, 'seq gap', seq, sequence))
    sequence = seq; cache[seq] = (request, reply)
    if uid in bindings: bindings[uid].append((request['operation'], event['tick'], payload['transfer_id']))
print('messages', len(messages), 'message-level fails', fails[:20])
for uid, ev in bindings.items():
    pickup = txs.get('physical_robot_q_pick_' + uid)
    ok = len(ev) == 2 and [e[0] for e in ev] == ['reserve_original_body', 'commit_robot_delivery']
    if len(ev) == 2: ok &= bool(pickup and ev[0][2] == ev[1][2] and ev[1][1] <= pickup['departed_tick'])
    print(uid, 'ok' if ok else 'FAIL', [(e[0], e[1]) for e in ev], 'q_pick departed', pickup and pickup['departed_tick'])
