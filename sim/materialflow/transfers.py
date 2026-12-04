"""Separate controller reservations from trusted physical-custody observations.

These classes have no actor, actuator, solver or hidden sensor handles. A control
receipt changes controller belief only. A native observer must separately supply
actual boundary/contact witnesses. Neither namespace can move or repair a body.
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass


def _name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Invalid '+label)
    return value


def _integer(value, label):
    if type(value) is not int or value < 0:
        raise ValueError('Nonnegative integer required: '+label)
    return value


class _Clock:
    def __init__(self):
        self.last_tick = 0

    def advance(self, now):
        _integer(now, 'clock tick')
        if now < self.last_tick:
            raise ValueError('Clock moved backwards; reconcile a new epoch explicitly')
        self.last_tick = now


@dataclass
class Reservation:
    transfer_id: str
    item_id: str
    sender: str
    receiver: str
    slot: str
    epoch: int
    created_tick: int
    ready_until_tick: int
    expected_arrival_tick: int
    state: str = 'RESERVED'
    departed_tick: int | None = None
    claimed_received_tick: int | None = None
    fault: str | None = None
    reconciled_tick: int | None = None
    reconciliation: dict | None = None


class ReceiverReservations:
    """Protocol/control beliefs, deliberately independent of physical truth.

    Slot readiness/clearance and arrival are *reported* observations. An admitted
    false report may fool this controller; the physical ledger does not repair it.
    Expiry before departure releases an unused reservation. After departure,
    freshness expiry or timeout retains its slot/item until a receiver claim or
    explicit later recovery protocol resolves the obligation.
    """
    def __init__(self, slots, *, epoch=0):
        self.epoch = _integer(epoch, 'epoch')
        if not isinstance(slots,dict) or not slots or any(not isinstance(v,(list,tuple)) or not v for v in slots.values()):
            raise ValueError('Nonempty receiving slot lists required')
        pairs = [(_name(r,'receiver'),_name(s,'slot')) for r,values in slots.items() for s in values]
        self.slots = set(pairs)
        if len(self.slots) != len(pairs):
            raise ValueError('Duplicate receiving slots')
        self.clock = _Clock()
        self.records = {}
        self.by_slot = {}
        self.by_item = {}
        self.reported_occupancy = {key: None for key in self.slots}
        self.events = []

    def _event(self, kind, tick, **values):
        self.events.append({'event':kind, 'tick':tick, 'epoch':self.epoch, **values})

    def _record(self, transfer_id, epoch):
        if type(epoch) is not int or epoch != self.epoch:
            raise ValueError('Stale or invalid epoch')
        if transfer_id not in self.records:
            raise ValueError('Unknown transfer')
        row = self.records[transfer_id]
        if row.epoch != epoch:
            raise ValueError('Historical transfer belongs to another epoch')
        return row

    def snapshot(self, transfer_id):
        return copy.deepcopy(asdict(self.records[transfer_id]))

    def report_slot(self, receiver, slot, item_id, *, now):
        self.clock.advance(now)
        key = (receiver, slot)
        if key not in self.slots:
            raise ValueError('Unknown receiving slot')
        if item_id is not None:
            _name(item_id, 'reported item')
        self.reported_occupancy[key] = item_id
        self._event('slot_report', now, receiver=receiver, slot=slot, reported_item=item_id)
        # This report never cancels an in-flight reservation.

    def reserve(self, transfer_id, item_id, sender, receiver, slot, *, epoch,
                now, ready_until_tick, expected_arrival_tick, reported_ready):
        self.clock.advance(now)
        for value, label in ((transfer_id,'transfer ID'),(item_id,'item ID'),
                             (sender,'sender'),(receiver,'receiver'),(slot,'slot')):
            _name(value, label)
        if type(epoch) is not int or epoch != self.epoch:
            raise ValueError('Stale or invalid epoch')
        if sender == receiver or type(reported_ready) is not bool:
            raise ValueError('Invalid route/readiness')
        _integer(ready_until_tick, 'ready expiry')
        _integer(expected_arrival_tick, 'expected arrival')
        signature = (item_id,sender,receiver,slot,epoch,ready_until_tick,expected_arrival_tick)
        if transfer_id in self.records:
            old = self.records[transfer_id]
            previous = (old.item_id,old.sender,old.receiver,old.slot,old.epoch,
                        old.ready_until_tick,old.expected_arrival_tick)
            if signature != previous:
                raise ValueError('Transfer ID reused with altered payload')
            return self.snapshot(transfer_id)  # No renewed lease or new allocation.
        key = (receiver, slot)
        if key not in self.slots:
            raise ValueError('Unknown receiving slot')
        if not now < ready_until_tick or expected_arrival_tick <= now:
            raise ValueError('Expired readiness or invalid arrival deadline')
        if not reported_ready or self.reported_occupancy[key] is not None:
            raise ValueError('Receiver reports unavailable')
        if key in self.by_slot or item_id in self.by_item:
            raise ValueError('Slot or item already reserved')
        row = Reservation(transfer_id,item_id,sender,receiver,slot,epoch,now,
                          ready_until_tick,expected_arrival_tick)
        self.records[transfer_id] = row
        self.by_slot[key] = self.by_item[item_id] = transfer_id
        self._event('reserved', now, **asdict(row))
        return self.snapshot(transfer_id)

    def depart(self, transfer_id, *, epoch, now):
        self.clock.advance(now)
        row = self._record(transfer_id, epoch)
        if row.departed_tick is not None:
            return self.snapshot(transfer_id)
        if row.state != 'RESERVED' or now >= row.ready_until_tick:
            raise ValueError('No fresh release permission')
        row.state, row.departed_tick = 'IN_TRANSIT', now
        self._event('controller_departure_claim', now, transfer_id=transfer_id, item_id=row.item_id)
        return self.snapshot(transfer_id)

    def _free_reservation(self, row):
        del self.by_slot[(row.receiver,row.slot)]
        del self.by_item[row.item_id]

    def advance_timeouts(self, now):
        self.clock.advance(now)
        for row in self.records.values():
            if row.state == 'RESERVED' and now >= row.ready_until_tick:
                row.state = 'EXPIRED_UNUSED'
                self._free_reservation(row)
                self._event('unused_reservation_expired', now, transfer_id=row.transfer_id)
            elif row.state == 'IN_TRANSIT' and now > row.expected_arrival_tick:
                row.state, row.fault = 'FAULT_HELD', 'arrival_timeout'
                self._event('arrival_timeout_slot_retained', now, transfer_id=row.transfer_id)

    def cancel_unstarted(self, transfer_id, *, epoch, now):
        self.clock.advance(now)
        row = self._record(transfer_id, epoch)
        if row.state == 'CANCELLED_UNUSED':
            return self.snapshot(transfer_id)
        if row.state != 'RESERVED' or row.departed_tick is not None:
            raise ValueError('Started movement requires explicit reconciliation, not cancellation')
        row.state = 'CANCELLED_UNUSED'
        self._free_reservation(row)
        self._event('unused_reservation_cancelled', now, transfer_id=transfer_id)
        return self.snapshot(transfer_id)

    def receiver_claim(self, transfer_id, *, epoch, receiver, now):
        self.clock.advance(now)
        row = self._record(transfer_id, epoch)
        if receiver != row.receiver:
            raise ValueError('Wrong receiver identity')
        if row.state == 'CLAIMED_RECEIVED':
            return self.snapshot(transfer_id)
        if row.state not in ('IN_TRANSIT','FAULT_HELD'):
            raise ValueError('No movement awaiting receiver claim')
        row.state, row.claimed_received_tick = 'CLAIMED_RECEIVED', now
        self._free_reservation(row)
        self.reported_occupancy[(row.receiver,row.slot)] = row.item_id
        self._event('receiver_claim_not_physical_proof', now, transfer_id=transfer_id,
                    item_id=row.item_id, receiver=receiver)
        return self.snapshot(transfer_id)

    def reconcile_held(self, transfer_id, witness, *, epoch, now, observers=('native.pose_contact', 'native.outbound_contact'), divert_to='SCRAP'):
        """S0-6 (docs/PLAN_NEXT_STEPS_20261109_EN.md): resolve a FAULT_HELD transfer only on a physical witness.

        The witness must come from a trusted observer at this tick and locate this item, resting supported and fully
        inside one zone. On the receiving zone the transfer completes (RECONCILED_RECEIVED); anywhere else the item is
        recorded for diversion to `divert_to` with REJECT cause 'transfer_fault' and the receiving slot is released
        (RECONCILED_DIVERTED; the physical move must still be witnessed by the custody ledger). Without such a witness
        nothing changes and the hold stays: the caller reports the outcome as censored. A timeout never decides.
        """
        self.clock.advance(now)
        row = self._record(transfer_id, epoch)
        if row.state in ('RECONCILED_RECEIVED','RECONCILED_DIVERTED'):
            return self.snapshot(transfer_id)
        if row.state != 'FAULT_HELD':
            raise ValueError('Only a FAULT_HELD transfer is reconciled')
        checks = witness.get('checks') if isinstance(witness, dict) else None
        if not (isinstance(witness, dict) and witness.get('observer') in observers and witness.get('tick') == now
                and (witness.get('item_id') == row.item_id or str(witness.get('body_path', '')).endswith('/' + row.item_id))
                and isinstance(witness.get('zone'), str) and witness['zone'].strip()
                and isinstance(checks, dict) and checks.get('supported') is True and checks.get('fully_inside') is True):
            self._event('reconciliation_witness_not_accepted', now, transfer_id=transfer_id, witness=copy.deepcopy(witness))
            raise ValueError('Reconciliation requires a trusted, current, supported location witness for this item')
        received = witness['zone'] == row.receiver
        row.state = 'RECONCILED_RECEIVED' if received else 'RECONCILED_DIVERTED'
        row.reconciled_tick = now
        row.reconciliation = {'witness': copy.deepcopy(witness),
                              'outcome': 'received' if received else 'diverted',
                              **({} if received else {'destination': divert_to, 'reject_cause': 'transfer_fault'})}
        self._free_reservation(row)
        if received:
            self.reported_occupancy[(row.receiver,row.slot)] = row.item_id
        self._event('held_transfer_reconciled', now, transfer_id=transfer_id, item_id=row.item_id,
                    outcome=row.reconciliation['outcome'], witnessed_zone=witness['zone'])
        return self.snapshot(transfer_id)

    def checkpoint(self):
        return {'schema':1,'epoch':self.epoch,'last_tick':self.clock.last_tick,
            'records':[asdict(row) for row in self.records.values()],
            'reported_occupancy':[{'receiver':r,'slot':s,'item_id':item}
                for (r,s),item in sorted(self.reported_occupancy.items())]}

    @classmethod
    def restore(cls, state, slots, *, new_epoch=None):
        """Restore obligations; a new epoch cannot discard unresolved movement."""
        if not isinstance(state,dict) or type(state.get('schema')) is not int or state['schema'] != 1:
            raise ValueError('Invalid reservation checkpoint')
        book = cls(slots,epoch=state['epoch'])
        book.clock.advance(state['last_tick'])
        live = {'RESERVED','IN_TRANSIT','FAULT_HELD'}
        terminal = {'CLAIMED_RECEIVED','EXPIRED_UNUSED','CANCELLED_UNUSED','RECONCILED_RECEIVED','RECONCILED_DIVERTED'}
        for value in state['records']:
            row = Reservation(**value)
            for field in ('transfer_id','item_id','sender','receiver','slot'):
                _name(getattr(row,field),field)
            for field in ('epoch','created_tick','ready_until_tick','expected_arrival_tick'):
                _integer(getattr(row,field),field)
            if (row.state not in live|terminal or row.created_tick > book.clock.last_tick
                    or row.ready_until_tick <= row.created_tick
                    or row.expected_arrival_tick <= row.created_tick
                    or (row.receiver,row.slot) not in book.slots or row.transfer_id in book.records):
                raise ValueError('Inconsistent reservation checkpoint')
            for value in (row.departed_tick,row.claimed_received_tick):
                if value is not None:
                    _integer(value,'checkpoint event tick')
                    if not row.created_tick <= value <= book.clock.last_tick:
                        raise ValueError('Checkpoint event outside clock interval')
            reconciled = row.state in {'RECONCILED_RECEIVED','RECONCILED_DIVERTED'}
            if reconciled != (row.reconciled_tick is not None) or reconciled != (row.reconciliation is not None):
                raise ValueError('Reconciliation record contradicts movement state')
            if reconciled:
                _integer(row.reconciled_tick,'reconciliation tick')
                if row.fault != 'arrival_timeout' or not (row.departed_tick or 0) <= row.reconciled_tick <= book.clock.last_tick:
                    raise ValueError('Reconciliation without a held transfer')
            if row.state in {'IN_TRANSIT','FAULT_HELD','CLAIMED_RECEIVED','RECONCILED_RECEIVED','RECONCILED_DIVERTED'} and row.departed_tick is None:
                raise ValueError('Movement state without departure')
            if row.state in {'RESERVED','EXPIRED_UNUSED','CANCELLED_UNUSED'} and (row.departed_tick is not None or row.claimed_received_tick is not None):
                raise ValueError('Unused reservation has movement timestamps')
            if row.departed_tick is not None and not row.created_tick <= row.departed_tick < row.ready_until_tick:
                raise ValueError('Departure did not have fresh permission')
            if row.state=='CLAIMED_RECEIVED' and row.claimed_received_tick is None:
                raise ValueError('Receipt state without receipt')
            if row.state!='CLAIMED_RECEIVED' and row.claimed_received_tick is not None:
                raise ValueError('Receipt timestamp contradicts movement state')
            if row.claimed_received_tick is not None and row.claimed_received_tick < row.departed_tick:
                raise ValueError('Receipt predates departure')
            book.records[row.transfer_id] = row
            if row.state in live:
                key = (row.receiver,row.slot)
                if row.epoch!=book.epoch or key in book.by_slot or row.item_id in book.by_item:
                    raise ValueError('Duplicate or stale live checkpoint reservation')
                book.by_slot[key] = book.by_item[row.item_id] = row.transfer_id
        seen = set()
        for row in state['reported_occupancy']:
            key = (row['receiver'],row['slot'])
            if key not in book.slots or key in seen:
                raise ValueError('Invalid checkpoint occupancy slot')
            if row['item_id'] is not None:
                _name(row['item_id'],'checkpoint item')
            book.reported_occupancy[key] = row['item_id'];seen.add(key)
        if seen != book.slots:
            raise ValueError('Checkpoint omits receiving slots')
        if new_epoch is not None and new_epoch != book.epoch:
            _integer(new_epoch,'new epoch')
            if book.by_item or new_epoch <= book.epoch:
                raise ValueError('Reconcile live transfers before advancing epoch')
            book.epoch = new_epoch
        book._event('checkpoint_restored_obligations_retained',book.clock.last_tick,
                    live_transfers=len(book.by_item))
        return book


class PhysicalCustody:
    """Audit actual observer witnesses, not controller claims or permissions.

    The adapter that calls observe_* must derive witnesses from actual native
    poses/contact/boundary observations. This class checks their identity and
    consistency; it is not itself a contact engine or a security sandbox.
    """
    def __init__(self, external_sources, observers):
        self.external_sources = set(external_sources)
        self.observers = set(observers)
        self.clock = _Clock()
        self.items, self.paths, self.transfers = {}, set(), {}
        self.events = []

    def admit(self, item_id, body_path, source, *, now):
        self.clock.advance(now)
        for value,label in ((item_id,'item'),(body_path,'body path'),(source,'source')):
            _name(value,label)
        if source not in self.external_sources:
            raise ValueError('Internal body admission is not an external source')
        if item_id in self.items or body_path in self.paths:
            raise ValueError('Duplicate body identity/path')
        self.items[item_id] = {'body_path':body_path,'owner':source,'in_transit':None}
        self.paths.add(body_path)
        self.events.append({'event':'external_body_admission','tick':now,'item_id':item_id,
                            'body_path':body_path,'source':source})

    def _witness(self, witness, *, now, body_path, zone, kind, required):
        self.clock.advance(now)
        return (isinstance(witness,dict) and witness.get('observer') in self.observers
                and type(witness.get('tick')) is int and witness['tick'] == now
                and witness.get('body_path') == body_path and witness.get('zone') == zone
                and witness.get('kind') == kind
                and isinstance(witness.get('checks'),dict)
                and all(witness.get('checks',{}).get(key) is True for key in required))

    def observe_departure(self, transfer_id, item_id, sender, receiver, witness, *, now):
        self.clock.advance(now)
        _name(transfer_id,'transfer ID')
        _name(sender,'sender');_name(receiver,'receiver')
        if sender==receiver:
            raise ValueError('Physical transfer needs two distinct ports')
        row = self.items[item_id]
        if transfer_id in self.transfers:
            old = self.transfers[transfer_id]
            if (item_id,sender,receiver) != (old['item_id'],old['sender'],old['receiver']):
                raise ValueError('Physical transfer ID conflict')
            return witness == old['departure_witness']
        if row['owner'] != sender or row['in_transit'] is not None:
            raise ValueError('Source custody does not match observed transfer')
        if not self._witness(witness,now=now,body_path=row['body_path'],zone=sender,
                             kind='departure',required=('crossed_source_boundary',)):
            return False
        self.transfers[transfer_id] = {'item_id':item_id,'sender':sender,'receiver':receiver,
            'departed_tick':now,'received_tick':None,'departure_witness':copy.deepcopy(witness)}
        row.update(owner='transit:'+transfer_id,in_transit=transfer_id)
        self.events.append({'event':'physical_departure','tick':now,'transfer_id':transfer_id,
                            'item_id':item_id,'body_path':row['body_path']})
        return True

    def observe_arrival(self, transfer_id, witness, *, now):
        self.clock.advance(now)
        tx = self.transfers[transfer_id]; row = self.items[tx['item_id']]
        if tx['received_tick'] is not None:
            return witness == tx['arrival_witness']
        if not self._witness(witness,now=now,body_path=row['body_path'],zone=tx['receiver'],
                             kind='arrival',required=('fully_inside','supported','released')):
            self.events.append({'event':'arrival_witness_not_accepted','tick':now,
                'transfer_id':transfer_id,'witness':copy.deepcopy(witness)})
            return False
        tx.update(received_tick=now,arrival_witness=copy.deepcopy(witness))
        row.update(owner=tx['receiver'],in_transit=None)
        self.events.append({'event':'physical_receipt','tick':now,'transfer_id':transfer_id,
                            'item_id':tx['item_id'],'body_path':row['body_path']})
        return True

    def observe_boundary_exit(self, item_id, zone, witness, *, now, terminal_zones):
        """S0-1N: a body leaves the model at the testbed boundary (external collection), from a last dock zone only.

        The witness must come from a registered observer and show the body fully inside that zone with a collection
        request; custody moves to BOUNDARY_SINK. No other exit from the model exists."""
        self.clock.advance(now)
        row = self.items[item_id]
        if zone not in set(terminal_zones) or row['owner'] != zone or row['in_transit'] is not None:
            raise ValueError('Boundary exit only from a last dock zone that holds the body')
        if not self._witness(witness,now=now,body_path=row['body_path'],zone=zone,kind='boundary_exit',
                             required=('last_zone','collection_requested','fully_inside')):
            return False
        row.update(owner='BOUNDARY_SINK',in_transit=None,exit=copy.deepcopy(witness))
        self.events.append({'event':'boundary_exit','tick':now,'item_id':item_id,'zone':zone,'body_path':row['body_path']})
        return True

    def observe_boundary_entry(self, transfer_id, item_id, zone, witness, *, now, entry_zones, supplier='EXTERNAL_SUPPLY'):
        """D4 (Goal 2 M1 W2): a body enters the testbed at the boundary from the external supplier, onto a declared
        infeed staging zone only.

        The body was admitted at reset with the supplier as its owner (its stock, parked beyond the boundary). The
        hand-over is an ordinary physical transfer from the supplier port to the infeed zone: this is its departure,
        whose witness (registered observer, zone = the supplier) must also show the infeed zone, its native free
        judgement and the supplier stock; its arrival is the ordinary arrival witness (observe_arrival) once the body
        rests fully inside and supported. No other entry into the model exists."""
        self.clock.advance(now)
        row = self.items[item_id]
        if (supplier not in self.external_sources or zone not in set(entry_zones)
                or row['owner'] != supplier or row['in_transit'] is not None):
            raise ValueError('Boundary entry only from the external supplier onto a declared infeed zone')
        if not self._witness(witness,now=now,body_path=row['body_path'],zone=supplier,kind='departure',
                             required=('crossed_source_boundary','infeed_zone','position_free','supplier_stock')):
            return False
        if not self.observe_departure(transfer_id,item_id,supplier,zone,witness,now=now):
            return False
        self.events.append({'event':'boundary_entry','tick':now,'transfer_id':transfer_id,'item_id':item_id,
                            'sender':supplier,'zone':zone,'body_path':row['body_path']})
        return True

    def control_claim(self, transfer_id, item_id, claimed_receiver, *, now):
        self.clock.advance(now)
        row = self.items[item_id]
        self.events.append({'event':'control_claim_comparison','tick':now,
            'transfer_id':transfer_id,'item_id':item_id,'claimed_receiver':claimed_receiver,
            'physical_owner':row['owner'],'agrees':row['owner']==claimed_receiver})
        return row['owner']==claimed_receiver


class SequencedCommands:
    """Cache exact command outcomes, including denials, within one epoch."""
    def __init__(self, execute, *, epoch):
        self.execute = execute
        self.epoch = _integer(epoch,'epoch')
        self.last_sequence, self.cache = 0, {}

    def handle(self, request):
        if (not isinstance(request,dict) or set(request)!={'epoch','sequence','operation','payload'}
                or type(request['epoch']) is not int or request['epoch']!=self.epoch
                or type(request['sequence']) is not int or request['sequence']<1
                or not isinstance(request['operation'],str) or not isinstance(request['payload'],dict)):
            return {'accepted':False,'reason':'invalid_or_stale_envelope'}
        seq = request['sequence']
        if seq in self.cache:
            old,reply = self.cache[seq]
            if old != request:
                return {'accepted':False,'reason':'sequence_payload_conflict'}
            return copy.deepcopy(reply)
        if seq != self.last_sequence+1:
            return {'accepted':False,'reason':'out_of_order'}
        try:
            outcome = self.execute(copy.deepcopy(request))
            if not isinstance(outcome,dict) or type(outcome.get('accepted')) is not bool:
                raise ValueError('Handler returned an invalid outcome')
        except Exception as exc:
            # The handler may have acted before raising. Exact replay must not
            # execute it a second time or claim the physical action did not occur.
            outcome = {'accepted':False,'reason':'execution_uncertain',
                       'outcome':'inconclusive','error_type':type(exc).__name__}
        reply = {**outcome,'epoch':self.epoch,'sequence':seq}
        self.cache[seq] = (copy.deepcopy(request),copy.deepcopy(reply))
        self.last_sequence = seq
        return copy.deepcopy(reply)
