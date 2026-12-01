"""Public-instrument Q502 unloading; no actor or physical-custody handle."""
from dataclasses import dataclass
import math
from .handling import HandlingImage
from .receiving import EntryReading
from .transfers import ReceiverReservations


def target_pose(name,transfer,package,outbound,route):
    """Declared actuator TCP target; never a payload pose assignment."""
    q=list(transfer['q502_body_center_m']);yaw=0.
    if name.startswith('U_Q_'):
        heights={'U_Q_HOVER':transfer['hover_above_body_m'],'U_Q_LOW':0.,'U_Q_CONTACT':transfer['contact_lift_m'],'U_Q_CLEAR':transfer['hover_above_body_m']}
        if name not in heights:raise ValueError('Unknown Q pickup target')
        q[2]+=heights[name]
    elif name=='U_DEPART':q=list(outbound['robot_departure_waypoint_m'])
    elif name=='U_OUT_CLEAR':q=list(outbound['robot_return_clear_waypoint_m'])
    elif name=='U_OUT_SAFE':q=list(transfer['robot_safe_tcp_m'])
    elif name in ('U_OUT_HOVER','U_OUT_LOW','U_OUT_RETRACT'):
        if route not in outbound['routes']:raise ValueError('Unknown supported receiving route')
        z=outbound['deck_z_m']+package['body_size_m'][2]/2+transfer['hover_above_body_m']
        if name=='U_OUT_LOW':z=transfer['q502_unload_tcp_z_m']
        q=[outbound['routes'][route]['world_x_m'],outbound['entry_y0_m']+outbound['internal_zone_lengths_m'][0]/2,z]
        yaw=outbound['required_body_yaw_rad']
    else:raise ValueError('Unknown original-body unload motion')
    return {'position_m':q,'yaw_rad':yaw}


@dataclass(frozen=True)
class UnloadImage:
    handling: HandlingImage
    entry: EntryReading
    fixture_clear: bool
    receiver_claimed_item: str | None = None

    def __post_init__(self):
        if not isinstance(self.handling,HandlingImage) or not isinstance(self.entry,EntryReading) or type(self.fixture_clear) is not bool:
            raise ValueError('Typed public unload instruments required')


class UnloadControl:
    motions={'U_Q_HOVER','U_Q_LOW','U_Q_CONTACT','U_Q_CLEAR','U_DEPART','U_OUT_HOVER','U_OUT_LOW','U_OUT_RETRACT','U_OUT_CLEAR','U_OUT_SAFE'}

    def __init__(self,plan,*,epoch=1,sequence_start=0):
        self.plan=plan;self.epoch=epoch;self.sequence=sequence_start
        self.state='IDLE';self.item=self.lane=self.route=self.mass=None
        self.last_tick=-1;self.state_since=0;self.stable_since=None;self.fault_reason=None
        self.messages=[];self.awaiting=None;self.events=[];self.reported_owner={}
        # S0-1N (opt-in by dock_full_retry_s): a dock_full refusal holds the body in U_BIND and retries the reservation.
        self.retry_tick=None;self.dock_full_since=None
        self.grip=ReceiverReservations({'ROBOT':['grip']},epoch=epoch)

    def token(self):return self.state+':unload:'+(self.item or 'idle')

    def _move(self,state,tick):
        self.events.append({'tick':tick,'from':self.state,'to':state,'item_id':self.item,'route':self.route})
        self.state=state;self.state_since=tick;self.stable_since=None

    def start(self,item_id,lane,route,gross_kg,tick,*,proof_verdict,fixture_clear):
        if self.state!='IDLE' or not item_id or lane not in ('A','B') or route not in ('GOOD','REJECT') or type(tick) is not int or tick<0:
            raise ValueError('Invalid original-body unload job')
        if not isinstance(gross_kg,(int,float)) or isinstance(gross_kg,bool) or not math.isfinite(gross_kg) or gross_kg<=0:
            raise ValueError('Finite measured gross mass required')
        if type(fixture_clear) is not bool or not fixture_clear or (route=='GOOD' and proof_verdict!='PASS') or (route=='REJECT' and proof_verdict!='REJECT'):
            raise ValueError('Proof verdict and measured safe fixture cleanup required')
        self.item,self.lane,self.route,self.mass=item_id,lane,route,float(gross_kg)
        self.tid=f'outbound_{self.epoch}_{item_id}';self.rid=f'qunload_{self.epoch}_{item_id}'
        self.retry_tick=None;self.dock_full_since=None
        self.reported_owner[item_id]='Q502';self._move('U_Q_HOVER',tick)

    def _request(self,operation,tick):
        self.sequence+=1
        request={'epoch':self.epoch,'sequence':self.sequence,'operation':operation,
                 'payload':{'tick':tick,'transfer_id':self.tid,'item_id':self.item,'route':self.route,'gross_kg':self.mass}}
        self.messages.append(request);self.awaiting=request

    def _stable(self,condition,tick,duration):
        self.stable_since=(tick if self.stable_since is None else self.stable_since) if condition else None
        return self.stable_since is not None and tick-self.stable_since>=round(duration*600)

    def _fault(self,reason,tick):
        self.fault_reason=reason;self._move('FAULT_HELD',tick)

    def step(self,tick,image,replies=()):
        if type(tick) is not int or tick<=self.last_tick or not isinstance(image,UnloadImage):raise ValueError('Invalid unload scan')
        self.last_tick=tick;h=image.handling;e=image.entry;p=self.plan
        self.grip.advance_timeouts(tick)
        if self.state not in ('IDLE','DONE','FAULT_HELD') and not image.fixture_clear and self.reported_owner.get(self.item)=='Q502':
            self._fault('fixture_not_clear_for_pickup',tick)
        for reply in replies:
            if self.awaiting is None or reply.get('epoch')!=self.epoch or reply.get('sequence')!=self.awaiting['sequence']:
                continue
            operation=self.awaiting['operation']
            if not reply.get('accepted'):
                if (reply.get('reason')=='dock_full' and operation=='reserve_original_body' and self.state=='U_BIND'
                        and p.get('dock_full_retry_s') is not None):
                    # Back-pressure (S0-1N): hold the body on Q502 under the closed jaws and ask again later.
                    self.awaiting=None
                    if self.dock_full_since is None:self.dock_full_since=tick
                    if tick-self.dock_full_since>round(p['dock_full_max_hold_s']*600):
                        self._fault('dock_full_hold_timeout',tick);continue
                    self.retry_tick=tick+round(p['dock_full_retry_s']*600)
                    self.events.append({'tick':tick,'event':'dock_full_hold','item_id':self.item,'route':self.route,
                                        'held_since_tick':self.dock_full_since,'retry_tick':self.retry_tick})
                    continue
                self._fault('receiver_binding_denied:'+reply.get('reason','unknown'),tick);self.awaiting=None;continue
            self.awaiting=None
            if self.state=='U_BIND' and operation=='reserve_original_body':
                if self.dock_full_since is not None:
                    self.events.append({'tick':tick,'event':'dock_full_released','item_id':self.item,'route':self.route,'held_ticks':tick-self.dock_full_since})
                self.dock_full_since=None;self.retry_tick=None
                self._request('commit_robot_delivery',tick);self._move('U_COMMIT',tick)
            elif self.state=='U_COMMIT' and operation=='commit_robot_delivery':
                self.grip.reserve(self.rid,self.item,'Q502','ROBOT','grip',epoch=self.epoch,now=tick,
                    ready_until_tick=tick+round(p['ready_message_validity_s']*600),
                    expected_arrival_tick=tick+round(p['grip_receipt_deadline_s']*600),reported_ready=True)
                self.grip.depart(self.rid,epoch=self.epoch,now=tick);self._move('U_Q_CONTACT',tick)
        done=h.motion_done and h.motion_token==self.token()
        if self.state=='U_BIND' and self.awaiting is None and self.retry_tick is not None and tick>=self.retry_tick:
            self.retry_tick=None;self._request('reserve_original_body',tick);self.state_since=tick
        if self.state=='U_Q_HOVER' and done:self._move('U_Q_LOW',tick)
        elif self.state=='U_Q_LOW' and done:self._move('U_CLOSE',tick)
        elif self.state=='U_CLOSE':
            if (h.jaws_closed and tick-self.state_since>=round(p['close_hold_s']*600)
                    and h.q_tag==self.item and h.q_load_kg>=p['receiver_supported_fraction']*self.mass):
                self._request('reserve_original_body',tick);self._move('U_BIND',tick)
        elif self.state=='U_Q_CONTACT':
            clear=h.q_tag is None and abs(h.q_load_kg)<p['q502_unloaded_fraction']*self.mass
            if self._stable(done and clear and h.grip_load_kg>=p['grip_load_min_fraction']*self.mass,tick,p['source_clear_stability_s']):
                self.grip.receiver_claim(self.rid,epoch=self.epoch,receiver='ROBOT',now=tick)
                self.reported_owner[self.item]='ROBOT';self._move('U_Q_CLEAR',tick)
        elif self.state=='U_Q_CLEAR' and done:self._move('U_DEPART',tick)
        elif self.state=='U_DEPART' and done:self._move('U_OUT_HOVER',tick)
        elif self.state=='U_OUT_HOVER' and done:self._move('U_OUT_LOW',tick)
        elif self.state=='U_OUT_LOW':
            if done and e.tag==self.item and e.stopped and e.load_kg>=p['receiver_supported_fraction']*self.mass:self._move('U_SOFT',tick)
        elif self.state=='U_SOFT':
            if self._stable(e.tag==self.item and e.stopped and e.load_kg>=p['receiver_supported_fraction']*self.mass
                            and abs(h.grip_load_kg)<p['released_grip_fraction']*self.mass,tick,p['receiver_support_stability_s']):self._move('U_OPEN',tick)
        elif self.state=='U_OPEN':
            if h.jaws_open and e.tag==self.item and e.load_kg>=p['receiver_supported_fraction']*self.mass and abs(h.grip_load_kg)<p['released_grip_fraction']*self.mass:self._move('U_OUT_RETRACT',tick)
        elif self.state=='U_OUT_RETRACT' and done:self._move('U_OUT_CLEAR' if 'U_OUT_CLEAR' in p['motion_durations_s'] else 'U_OUT_SAFE',tick)
        elif self.state=='U_OUT_CLEAR' and done:self._move('U_OUT_SAFE',tick)
        elif self.state=='U_OUT_SAFE' and done:self._move('U_WAIT_RECEIPT',tick)
        elif self.state=='U_WAIT_RECEIPT':
            if image.receiver_claimed_item==self.item and e.robot_clear and e.gripper_released:
                self.reported_owner[self.item]=self.route+'_00';self._move('DONE',tick)
        if self.state not in ('IDLE','DONE','FAULT_HELD'):
            timeout=p['motion_durations_s'].get(self.state,p['binding_timeout_s'])+p['motion_timeout_extra_s']
            if self.state=='U_WAIT_RECEIPT':timeout=p['receipt_timeout_s']
            if tick-self.state_since>round(timeout*600):self._fault('phase_timeout:'+self.state,tick)
        mode='SOFT' if self.state=='U_SOFT' else ('OPEN' if self.state in ('IDLE','U_Q_HOVER','U_Q_LOW','U_OPEN','U_OUT_RETRACT','U_OUT_CLEAR','U_OUT_SAFE','U_WAIT_RECEIPT','DONE') else 'HOLD')
        return {'state':self.state,'item_id':self.item,'lane':self.lane,'route':self.route,
                'motion':self.state if self.state in self.motions else None,'motion_token':self.token(),
                'grip_mode':mode,'fault':self.fault_reason}

    def drain_messages(self):
        out=self.messages;self.messages=[];return out

    def summary(self):
        return {'state':self.state,'item_id':self.item,'lane':self.lane,'route':self.route,'reported_gross_kg':self.mass,
                'reported_owner':dict(self.reported_owner),'fault':self.fault_reason,'destination_transfer_id':getattr(self,'tid',None),
                'awaiting_receiver_sequence':self.awaiting['sequence'] if self.awaiting else None,'grip_reservations':self.grip.checkpoint(),
                'receiver_claim_is_not_physical_custody':True}
