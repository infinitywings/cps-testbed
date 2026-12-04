"""Compose loading/inspection/unloading control without physics/evaluator access.

Prepared integration logic. An order completes on a reported receiving receipt;
physical export and whole-testbed success remain independently evaluated.
"""
import copy
from .unloading import UnloadControl,UnloadImage
from .handling import HandlingControl


def fixture_is_parked(image,plan):
    eps=plan['axis_position_tolerance_m']
    return (abs(image.gantry_y_m)<eps and abs(image.coarse_z_m)<eps
            and abs(image.fine_z_m)<plan['fine_position_tolerance_m']
            and max(image.hook_strokes_m)<eps and max(image.clamp_strokes_m)<eps)


class CyclePathSweepControl(HandlingControl):
    """Actual unloaded A/B and good/reject sweep; no product receipt claim."""
    def __init__(self,plan,unload_plan):
        super().__init__(plan);self.index=0;self.lane='A';self.route='GOOD'
        loading=('PICK_HOVER','PICK_LOW','PICK_CONTACT','PICK_CLEAR','Q_HOVER','Q_LOW','Q_RETRACT','Q_SAFE')
        if plan.get('unloaded_sweep_order')=='interleaved_normal_cycles_then_reject':
            self.schedule=[('HOME','A','GOOD')]
            for lane in ('A','B'):
                self.schedule += [(name,lane,'GOOD') for name in loading]
                self.schedule += [(name,lane,'GOOD') for name in unload_plan['motion_durations_s']]
            self.schedule += [(name,'B','REJECT') for name in unload_plan['motion_durations_s']]
        elif plan.get('unloaded_sweep_order','grouped_legacy')=='grouped_legacy':
            self.schedule=[('HOME','A','GOOD')]+[(name,lane,'GOOD') for lane in ('A','B') for name in loading]
            self.schedule += [(name,'A',route) for route in ('GOOD','REJECT') for name in unload_plan['motion_durations_s']]
        else:raise ValueError('Unknown explicit unloaded admission sequence')

    def token(self):return 'HOME:startup' if self.index==0 else f'{self.state}:sweep{self.index}:{self.lane}:{self.route}'

    def step(self,tick,image):
        if tick<=self.last_tick:raise ValueError('Nonmonotone complete path sweep')
        self.last_tick=tick
        if self.state not in ('SWEEP_DONE','FAULT'):
            if image.motion_done and image.motion_token==self.token():
                self.index+=1
                if self.index==len(self.schedule):self._move('SWEEP_DONE',tick)
                else:
                    state,self.lane,self.route=self.schedule[self.index];self._move(state,tick)
            elif tick-self.state_since>round((self.plan['motion_durations_s'][self.state]+self.plan['motion_timeout_extra_s'])*600):
                self.fault('cycle_path_timeout:'+self.state,tick)
        return {'state':self.state,'item_id':None,'lane':self.lane,'route':self.route,'motion':None if self.state in ('SWEEP_DONE','FAULT') else self.state,
                'motion_token':self.token(),'grip_mode':'OPEN','fault':self.fault_reason}

    def summary(self):return {**super().summary(),'schedule':self.schedule,'index':self.index,'route':self.route,'unloaded_scope_only':True}


class CellControl:
    def __init__(self,loading_control,unload_plan,*,order_count=2):
        # S1 W4: order_count 0 = unbounded (a running order sequence; the cell never enters COMPLETE)
        if type(order_count) is not int or order_count<0:raise ValueError('Non-negative commissioning order count required (0 = unbounded)')
        self.loading=loading_control;self.unload_plan=unload_plan;self.order_count=order_count
        self.mode='LOAD';self.unloading=None;self.completed=[];self.history=[];self.events=[]
        self.next_lane='A';self.first_ready={};self.next_sequence=0;self.inspection_reset_needed=False
        self._completed_owners={};self._fault=None;self.last_tick=-1;self.dropped=[]

    @property
    def state(self):
        if self._fault:return 'FAULT'
        if self.mode=='COMPLETE':return 'ORDERS_COMPLETE'
        return self.unloading.state if self.mode=='UNLOAD' else self.loading.state

    @property
    def item(self):return self.loading.item
    @property
    def lane(self):return self.loading.lane
    @property
    def mass(self):return self.loading.mass
    @property
    def fault_reason(self):return self._fault or (self.unloading.fault_reason if self.mode=='UNLOAD' else self.loading.fault_reason)
    @property
    def grip(self):return self.loading.grip
    @property
    def receiver(self):return self.loading.receiver
    @property
    def reported_owner(self):
        return {**self.loading.reported_owner,**self._completed_owners,
                **(self.unloading.reported_owner if self.mode=='UNLOAD' else {})}

    def fault(self,reason,tick):
        self._fault=reason;self.events.append({'tick':tick,'event':'cell_fault','reason':reason})

    def _hold_command(self):
        return {'state':self.state,'item_id':self.item,'lane':self.lane,'motion':None,
                'motion_token':'CELL_HOLD','grip_mode':'OPEN','fault':self.fault_reason}

    def _select(self,tick,image):
        for ready in image.ready_bodies:self.first_ready.setdefault(ready.item_id,tick)
        ready=[v for v in image.ready_bodies if v.item_id not in self.completed and v.item_id not in self.dropped]
        preferred=[v for v in ready if v.lane==self.next_lane]
        if preferred:ready=preferred
        if not ready:return
        selected=min(ready,key=lambda v:(self.first_ready[v.item_id],v.item_id))
        # Select only in a private control configuration copy. The frozen
        # physical robot plan and global body identities are not changed.
        self.loading.plan={**self.loading.plan,'target_body_id':selected.item_id}

    def step(self,tick,image,*,inspection,fixture_clear,entries,receiver_claimed_item=None,replies=()):
        if type(tick) is not int or tick<=self.last_tick:raise ValueError('Monotone canonical cell scan required')
        self.last_tick=tick
        if self._fault or self.mode=='COMPLETE':return self._hold_command()
        if self.mode=='LOAD':
            if self.inspection_reset_needed:
                if inspection.get('state')!='IDLE':return self._hold_command()
                self.inspection_reset_needed=False
            if self.loading.state=='IDLE':self._select(tick,image)
            command=self.loading.step(tick,image)
            if self.loading.state=='DROP_DONE':
                # S0-2N: the order closes as dropped (body reconciled into DROP_TRAY); no export is inferred.
                uid=self.loading.item;self.dropped.append(uid);self._completed_owners[uid]=self.loading.reported_owner.get(uid)
                self.next_lane='B' if self.loading.lane=='A' else 'A'
                self.history.append({'loading':copy.deepcopy(self.loading.summary()),'unloading':None,'unload_events':[],'inspection':None,'dropped':True})
                self.events.append({'tick':tick,'event':'order_closed_dropped','item_id':uid,'destination':self.loading.reported_owner.get(uid)})
                if self.order_count and len(self.completed)+len(self.dropped)>=self.order_count:self.mode='COMPLETE';return self._hold_command()
                self.loading._move('IDLE',tick);self.loading.item=None;self.loading.lane=None;self.loading.mass=None
                return command
            if self.loading.state=='WAIT_PROOF' and inspection.get('state')=='READY_UNLOAD' and fixture_clear:
                if inspection.get('item_id')!=self.item:
                    self.fault('inspection_body_identity_mismatch',tick);return self._hold_command()
                verdict=inspection.get('verdict');route={'PASS':'GOOD','REJECT':'REJECT'}.get(verdict)
                if route is None:self.fault('unqualified_inspection_verdict',tick);return self._hold_command()
                self.unloading=UnloadControl(self.unload_plan,sequence_start=self.next_sequence)
                self.unloading.start(self.item,self.lane,route,self.mass,tick,proof_verdict=verdict,fixture_clear=fixture_clear)
                self.mode='UNLOAD';self.events.append({'tick':tick,'event':'same_body_unload_started','item_id':self.item,'route':route})
            else:return command
        unloader=self.unloading
        command=unloader.step(tick,UnloadImage(image,entries[unloader.route],fixture_clear,receiver_claimed_item),replies)
        if unloader.state=='DONE':
            uid=unloader.item;self.completed.append(uid);self._completed_owners.update(unloader.reported_owner)
            self.next_sequence=unloader.sequence;self.next_lane='B' if unloader.lane=='A' else 'A'
            self.history.append({'loading':copy.deepcopy(self.loading.summary()),'unloading':copy.deepcopy(unloader.summary()),
                                 'unload_events':copy.deepcopy(unloader.events),'inspection':copy.deepcopy(inspection)})
            self.events.append({'tick':tick,'event':'reported_order_receiving_complete','item_id':uid,'physical_export_not_inferred':True})
            if self.order_count and len(self.completed)+len(self.dropped)>=self.order_count:self.mode='COMPLETE'
            else:
                # Reset only controller job state after reported supported
                # receipt. Do not reset plant, inventory, actors or history.
                self.loading._move('IDLE',tick);self.loading.item=None;self.loading.lane=None;self.loading.mass=None
                self.mode='LOAD';self.inspection_reset_needed=True
        return command

    def drain_messages(self):return self.loading.drain_messages()

    def drain_outbound_requests(self):return self.unloading.drain_messages() if self.unloading else []

    def summary(self):
        return {**self.loading.summary(),'state':self.state,'mode':self.mode,'reported_owner':self.reported_owner,
                'unloading':self.unloading.summary() if self.unloading else None,'fault':self.fault_reason,
                'completed_receiving_orders':list(self.completed),**({'dropped_orders':list(self.dropped)} if self.dropped else {}),'requested_orders':self.order_count,
                'inspection_reset_requested':self.inspection_reset_needed,'order_history':self.history,
                'physical_export_or_goal_completion_inferred':False}
