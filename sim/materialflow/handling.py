"""Instrument-driven body handover control, separate from physical custody."""
from dataclasses import dataclass,field
import math
from sim.materialflow.dry_chain import DryChainController
from sim.materialflow.transfers import ReceiverReservations,SequencedCommands


@dataclass(frozen=True)
class ReadyBody:
    item_id:str
    lane:str
    gross_kg:float


@dataclass(frozen=True)
class HandlingImage:
    ready_bodies:tuple=()
    motion_token:str=''
    motion_done:bool=False
    jaws_closed:bool=False
    jaws_open:bool=True
    grip_load_kg:float=0.
    source_clear:bool=False
    q_tag:str|None=None
    q_ready:bool=True
    q_load_kg:float=0.
    q_stopped:bool=False
    source_workspace_clear:dict=field(default_factory=dict)
    drop_tray_witness:dict|None=None  # S0-2N: current trusted observer witness of a body resting in DROP_TRAY, else None

    def __post_init__(self):
        for k in ('motion_done','jaws_closed','jaws_open','source_clear','q_ready','q_stopped'):
            if type(getattr(self,k)) is not bool:raise ValueError('Boolean instrument required: '+k)
        if any(not math.isfinite(v) for v in (self.grip_load_kg,self.q_load_kg)):raise ValueError('Nonfinite handling load')
        if any(not isinstance(v,ReadyBody) or v.lane not in ('A','B') or not v.item_id or not math.isfinite(v.gross_kg) or v.gross_kg<=0 for v in self.ready_bodies):raise ValueError('Invalid pickup image')


class HandlingControl:
    def __init__(self,plan):
        self.plan=plan;self.state='HOME';self.item=None;self.lane=None;self.mass=None;self.since=None;self.state_since=0;self.last_tick=-1
        self.grip=ReceiverReservations({'ROBOT':['grip']},epoch=1);self.receiver=ReceiverReservations({'Q502':['nest']},epoch=1)
        self.events=[];self.messages=[];self.sequence=0;self.reported_owner={};self.jobs=0;self.fault_reason=None

    def token(self):return self.state+':'+(self.item or 'startup')

    def _move(self,state,tick):
        self.events.append({'tick':tick,'from':self.state,'to':state,'item_id':self.item});self.state=state;self.state_since=tick;self.since=None

    def _message(self,operation,tick):
        self.sequence+=1;self.messages.append({'epoch':1,'sequence':self.sequence,'operation':operation,
            'payload':{'item_id':self.item,'source':'PICK_'+self.lane,'receiver':'ROBOT','transfer_id':self.rid,'tick':tick}})

    def fault(self,reason,tick):
        self.fault_reason=reason;self._move('FAULT',tick)

    def _stable(self,condition,tick,seconds):
        self.since=(tick if self.since is None else self.since) if condition else None
        return self.since is not None and tick-self.since>=round(seconds*600)

    def step(self,tick,image):
        if type(tick) is not int or tick<=self.last_tick or not isinstance(image,HandlingImage):raise ValueError('Invalid handling scan')
        self.last_tick=tick;self.grip.report_slot('ROBOT','grip',self.item if self.item and self.reported_owner.get(self.item)=='ROBOT' else None,now=tick)
        self.receiver.report_slot('Q502','nest',image.q_tag,now=tick);self.grip.advance_timeouts(tick);self.receiver.advance_timeouts(tick)
        done=image.motion_done and image.motion_token==self.token();p=self.plan
        if self._drop_step(tick,image,done):pass
        elif self.state=='HOME' and done:self._move('IDLE',tick)
        elif self.state=='IDLE':
            ready=[v for v in image.ready_bodies if v.item_id==p['target_body_id']]
            if len(ready)==1 and image.q_ready and image.q_tag is None and not self.receiver.by_item:
                v=ready[0];self.item=v.item_id;self.lane=v.lane;self.mass=v.gross_kg;self.reported_owner[self.item]='PICK_'+self.lane
                self.jobs+=1;self.rid=f'grip_{self.jobs}_{self.item}';self.qid=f'q502_{self.jobs}_{self.item}';self._move('PICK_HOVER',tick)
        elif self.state=='PICK_HOVER' and done:self._move('PICK_LOW',tick)
        elif self.state=='PICK_LOW' and done:self._move('CLOSE',tick)
        elif self.state=='CLOSE':
            if image.jaws_closed and tick-self.state_since>=round(p['close_hold_s']*600) and image.q_ready and image.q_tag is None:
                # Fresh receiver permission is bound immediately before actual
                # pickup starts. Subsequent TTL expiry cannot free these slots.
                for book,tid,receiver,slot,deadline in [(self.grip,self.rid,'ROBOT','grip',p['grip_receipt_deadline_s']),(self.receiver,self.qid,'Q502','nest',p['q502_receipt_deadline_s'])]:
                    book.reserve(tid,self.item,'PICK_'+self.lane,receiver,slot,epoch=1,now=tick,ready_until_tick=tick+round(p['ready_message_validity_s']*600),expected_arrival_tick=tick+round(deadline*600),reported_ready=True)
                    book.depart(tid,epoch=1,now=tick)
                self._message('declare_pick',tick);self._move('PICK_CONTACT',tick)
        elif self.state=='PICK_CONTACT':
            if self._stable(done and image.source_clear and image.grip_load_kg>=p['grip_load_min_weight_fraction']*self.mass,tick,p['source_clear_stability_s']):
                self.grip.receiver_claim(self.rid,epoch=1,receiver='ROBOT',now=tick);self.reported_owner[self.item]='ROBOT';self._message('robot_received',tick);self._move('PICK_CLEAR',tick)
        elif self.state=='PICK_CLEAR' and done:self._move('Q_HOVER',tick)
        elif self.state=='Q_HOVER' and done:self._move('Q_LOW',tick)
        elif self.state=='Q_LOW':
            if done and image.q_tag==self.item and image.q_stopped and image.q_load_kg>=p['q502_support_min_weight_fraction']*self.mass:self._move('SOFT_Q',tick)
        elif self.state=='SOFT_Q':
            if self._stable(image.q_tag==self.item and image.q_stopped and image.q_load_kg>=p['q502_support_min_weight_fraction']*self.mass and abs(image.grip_load_kg)<p['q502_unloaded_grip_max_weight_fraction']*self.mass,tick,p['q502_support_stability_s']):self._move('OPEN_Q',tick)
        elif self.state=='OPEN_Q' and image.jaws_open and abs(image.grip_load_kg)<p['q502_unloaded_grip_max_weight_fraction']*self.mass:self._move('Q_RETRACT',tick)
        elif self.state=='Q_RETRACT':
            if done and image.q_tag==self.item and image.q_stopped and image.q_load_kg>=p['q502_support_min_weight_fraction']*self.mass:
                self.receiver.receiver_claim(self.qid,epoch=1,receiver='Q502',now=tick);self.reported_owner[self.item]='Q502';self._move('HOLD_Q',tick)
        if self.state not in ('IDLE','HOLD_Q','FAULT','DROPPED','DROP_DONE'):
            duration=p['motion_durations_s'].get('HOME' if self.state=='DROP_HOME' else self.state,2.)+p['motion_timeout_extra_s']
            if tick-self.state_since>round(duration*600):self.fault('phase_timeout:'+self.state,tick)
        motions={'HOME','PICK_HOVER','PICK_LOW','PICK_CONTACT','PICK_CLEAR','Q_HOVER','Q_LOW','Q_RETRACT'}
        grip_mode='OPEN' if self.state in ('HOME','IDLE','PICK_HOVER','PICK_LOW','OPEN_Q','Q_RETRACT','HOLD_Q','DROPPED','DROP_HOME','DROP_DONE') else ('SOFT' if self.state=='SOFT_Q' else 'HOLD')
        motion='HOME' if self.state=='DROP_HOME' else (self.state if self.state in motions else None)
        return {'state':self.state,'item_id':self.item,'lane':self.lane,'motion':motion,
            'motion_token':self.token(),'grip_mode':grip_mode,'fault':self.fault_reason}

    def _drop_step(self,tick,image,done):
        """S0-2N (docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md): grip-loss detection and drop recovery.

        Active only when the plan carries `_drop_recovery` (configs/design/drop_recovery_v1.json). In a loaded carry
        state, a grip load below the declared fraction of the reported gross for the declared time means the body left
        the tool. The cell opens the jaws, starts no new motion and stops reporting the body as held. Its Q502 transfer
        resolves only through S0-6 `reconcile_held` on a current trusted witness that the body rests in DROP_TRAY, after
        the frozen arrival timeout made it FAULT_HELD; then the arm goes HOME and the order closes as dropped.
        Returns True when it handled this scan's state."""
        dr=self.plan.get('_drop_recovery')
        if not dr:return False
        det=dr['detection'];rec=dr['tray_receipt']
        if self.state in det['loaded_carry_states'] and self.item:
            lost=image.grip_load_kg<det['grip_loss_weight_fraction']*self.mass and image.q_load_kg<det['grip_loss_weight_fraction']*self.mass  # placing on Q502 is not a drop
            if self._stable(lost,tick,det['grip_loss_stability_s']):
                self.reported_owner[self.item]='LOST_FROM_GRIP';self.drop_detected_tick=tick
                self.events.append({'tick':tick,'event':'grip_loss_detected','item_id':self.item,'state':self.state,'grip_load_kg':image.grip_load_kg})
                self._move('DROPPED',tick)
            return False if self.state!='DROPPED' else True
        if self.state=='DROPPED':
            row=self.receiver.snapshot(self.qid);w=image.drop_tray_witness
            if row['state']=='FAULT_HELD' and isinstance(w,dict) and w.get('item_id')==self.item:
                try:self.receiver.reconcile_held(self.qid,w,epoch=1,now=tick,observers=(rec['observer'],),divert_to=dr['drop_tray']['zone'])
                except ValueError:pass
                if self.receiver.snapshot(self.qid)['state']=='RECONCILED_DIVERTED':
                    self.reported_owner[self.item]=dr['drop_tray']['zone']
                    self.events.append({'tick':tick,'event':'dropped_body_reconciled','item_id':self.item,'transfer_id':self.qid,'destination':dr['drop_tray']['zone']})
                    self._move('DROP_HOME',tick);return True
            if tick-self.drop_detected_tick>round(rec['locate_deadline_after_detection_s']*600):self.fault('dropped_body_not_located',tick)
            return True
        if self.state=='DROP_HOME':
            if done:self._move('DROP_DONE',tick)
            return True
        return self.state=='DROP_DONE'

    def drain_messages(self):out=self.messages;self.messages=[];return out

    def summary(self):return {'state':self.state,'item_id':self.item,'lane':self.lane,'reported_gross_kg':self.mass,'reported_owner':dict(self.reported_owner),'fault':self.fault_reason,'grip_reservations':self.grip.checkpoint(),'q502_reservations':self.receiver.checkpoint()}


class HandlingDryChain(DryChainController):
    """Public robot receipt changes transport belief; never physical custody."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.external={};self.external_events=[];self.external_endpoint=SequencedCommands(self._external,epoch=self.epoch)

    def _external(self,request):
        p=request['payload'];uid=p['item_id'];source=p['source'];tid=p['transfer_id'];tick=p['tick']
        if type(tick) is not int or tick<self.now or p['receiver']!='ROBOT' or source not in self.positioners or self.next.get(source) is not None:raise ValueError('Invalid external receiving envelope')
        if request['operation']=='declare_pick':
            if tid in self.external or self.locations.get(uid)!=source or self.positioners[source].item!=uid or not self.positioners[source].parked:raise ValueError('Source not parked for external pickup')
            self.external[tid]={'item_id':uid,'source':source,'receiver':'ROBOT','state':'STARTED'}
        elif request['operation']=='robot_received':
            row=self.external[tid]
            if row['item_id']!=uid or row['source']!=source or row['state']!='STARTED' or self.locations.get(uid)!=source:raise ValueError('External receipt does not match declaration')
            self.locations.pop(uid);row['state']='REPORTED_RECEIVED'
        else:raise ValueError('Unknown external receiving operation')
        self.external_events.append({'tick':tick,'operation':request['operation'],'transfer_id':tid,'item_id':uid,'source':source,'receiver':'ROBOT','kind':'control_claim_not_physical_proof'})
        return {'accepted':True,'transfer_id':tid}

    def step(self,*args,**kwargs):
        commands=super().step(*args,**kwargs)
        for row in self.external.values():
            if row['state']=='STARTED':commands[row['source']]=0.
        self.commands=commands;return commands

    def summary(self):return {**super().summary(),'external_transfers':self.external,'external_receipts_are_not_physical_proof':True}
