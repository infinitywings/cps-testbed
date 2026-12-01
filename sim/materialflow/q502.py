"""Public-instrument retention test; no private bond or custody authority."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class ProofImage:
    body_tag: str | None = None
    lid_tag: str | None = None
    robot_clear: bool = False
    body_position_m: tuple = (0., 0., 0.)
    body_speed_m_s: float = 0.
    deck_load_kg: float = 0.
    lid_relative_z_m: float = 0.
    lid_gap_m: float = 0.
    clamp_contact_N: tuple = (0., 0.)
    clamp_strokes_m: tuple = (0., 0.)
    gantry_y_m: float = 0.
    coarse_z_m: float = 0.
    fine_z_m: float = 0.
    fine_velocity_m_s: float = 0.
    hook_strokes_m: tuple = (0., 0.)
    lid_pull_N: float = 0.
    scrap_count: int = 0
    lid_position_m: tuple | None = None

    def __post_init__(self):
        if type(self.robot_clear) is not bool or type(self.scrap_count) is not int or self.scrap_count < 0:
            raise ValueError('Invalid fixture Boolean/count instrument')
        groups = (self.body_position_m, self.clamp_contact_N, self.clamp_strokes_m, self.hook_strokes_m)
        if [len(v) for v in groups] != [3, 2, 2, 2]:
            raise ValueError('Malformed fixture instrument vector')
        scalars = [self.body_speed_m_s, self.deck_load_kg, self.lid_relative_z_m,
                   self.lid_gap_m, self.gantry_y_m, self.coarse_z_m, self.fine_z_m,
                   self.fine_velocity_m_s, self.lid_pull_N]
        if not all(math.isfinite(x) for v in groups for x in v) or not all(math.isfinite(x) for x in scalars):
            raise ValueError('Nonfinite fixture instrument')
        if self.lid_position_m is not None and (len(self.lid_position_m)!=3 or not all(math.isfinite(v) for v in self.lid_position_m)):
            raise ValueError('Malformed public lid-position instrument')


class ProofControl:
    def __init__(self, plan):
        self.plan = plan
        self.state = 'IDLE'
        self.item = self.lid = None
        self.gross = None
        self.last_tick = -1
        self.state_since = 0
        self.stable_since = None
        self.proof_since = None
        self.baseline = None
        self.events = []
        self.verdict = self.reason = None
        self.qualified_since = None
        self.hold_samples = 0
        self.force_range = [math.inf, -math.inf]
        self.maximum_relative_motion = 0.
        self.scrap_reserved = False
        self.last_command = None
        self.dock_target = -plan['gantry_home_y_offset_m']
        self.scrap_before = None
        self.scrap_since = None
        self.image_scrap_count = 0
        # Q502 v9 (opt-in by maximum_recoverable_lid_offset_y_m): a lid beyond the seated domain can only be rejected.
        self.outside_seated = False

    def _move(self, state, tick):
        self.events.append({'tick': tick, 'from': self.state, 'to': state, 'item_id': self.item})
        self.state = state
        self.state_since = tick
        self.stable_since = None

    def _finish(self, verdict, reason, tick):
        self.verdict, self.reason = verdict, reason
        self.events.append({'tick': tick, 'event': 'proof_verdict', 'verdict': verdict,
                            'reason': reason, 'item_id': self.item, 'lid_id': self.lid})
        if verdict == 'PASS':
            self._move('FINE_HOME', tick)
        elif verdict == 'REJECT' and self.plan.get('reject_recovery') and self.state == 'PROOF':
            # Declared reject recovery: carry the separated lid on the hooks to the finite scrap tray, then release the
            # still-clamped body for REJECT unloading. Failure anywhere in it becomes INDETERMINATE and holds everything.
            self.scrap_before = self.image_scrap_count
            self._move('SCRAP_LIFT', tick)
        else:
            self._move('FAULT_HELD', tick)

    def step(self, tick, image, *, request_body=None, reported_gross_kg=None):
        if type(tick) is not int or tick <= self.last_tick or not isinstance(image, ProofImage):
            raise ValueError('Invalid proof scan')
        self.last_tick = tick
        self.image_scrap_count = image.scrap_count
        p = self.plan
        eps = p['axis_position_tolerance_m']
        stroke = p['hook_open_y_m'] - p['hook_closed_y_m']
        active = self.state not in ('IDLE', 'READY_UNLOAD', 'FAULT_HELD')
        if active and (not image.robot_clear or image.body_tag != self.item):
            self._finish('INDETERMINATE', 'robot_intrusion_or_lost_body_tag', tick)
        if self.state == 'IDLE' and request_body is not None:
            if not isinstance(reported_gross_kg, (int, float)) or not math.isfinite(reported_gross_kg) or reported_gross_kg < p['minimum_gross_kg']:
                self.item = request_body
                self._finish('INDETERMINATE', 'insufficient_or_invalid_supported_mass', tick)
            elif (image.robot_clear and image.body_tag == request_body and image.lid_tag
                  and abs(image.lid_gap_m) <= p['initial_lid_gap_tolerance_m']
                  and image.deck_load_kg >= .8 * reported_gross_kg
                  and image.scrap_count < p['scrap_capacity_lids']):
                self.item, self.lid, self.gross = request_body, image.lid_tag, reported_gross_kg
                self.scrap_reserved = True
                self._move('CLAMP', tick)
        elif self.state == 'CLAMP':
            stable = (min(image.clamp_contact_N) >= p['clamp_contact_min_N']
                      and image.body_speed_m_s <= p['maximum_body_speed_m_s'])
            self.stable_since = (tick if self.stable_since is None else self.stable_since) if stable else None
            if self.stable_since is not None and tick-self.stable_since >= round(p['clamp_stable_s']*600):
                self.baseline = (tuple(image.body_position_m), image.lid_relative_z_m)
                if p.get('use_public_tag_alignment',False):
                    target_position=image.body_position_m
                    if p.get('alignment_reference','body')=='lid':
                        offset=None if image.lid_position_m is None else abs(image.lid_position_m[1]-image.body_position_m[1])
                        recoverable=p.get('maximum_recoverable_lid_offset_y_m')
                        if offset is not None and offset<=p['maximum_lid_body_tag_offset_y_m']:target_position=image.lid_position_m
                        elif offset is not None and recoverable is not None and offset<=recoverable:
                            # Beyond the capper's seated domain but within the skirt clearance: the closure is already
                            # defective, so this job may still prove separation (REJECT, scrap recovery) but never PASS.
                            self.outside_seated=True;target_position=image.lid_position_m
                            self.events.append({'tick':tick,'event':'lid_outside_seated_domain','item_id':self.item,'lid_id':self.lid,'offset_y_m':offset})
                        else:self._finish('INDETERMINATE','lid_tag_missing_or_outside_fixture_domain',tick)
                    self.dock_target=target_position[1]-p['gantry_home_world_y_m']
                if self.state=='FAULT_HELD':pass
                elif abs(self.dock_target+p['gantry_home_y_offset_m'])>p.get('gantry_alignment_limit_m',0.)+1e-10:
                    self._finish('INDETERMINATE','body_tag_outside_fixture_alignment_travel',tick)
                else:self._move('DOCK', tick)
        elif self.state == 'DOCK' and abs(image.gantry_y_m-self.dock_target) < eps:
            self._move('LOWER', tick)
        elif self.state == 'LOWER' and abs(image.coarse_z_m-(p['probe_lower_z_m']-p['probe_home_z_m'])) < eps:
            self._move('HOOK', tick)
        elif self.state == 'HOOK' and all(abs(v-stroke) < eps for v in image.hook_strokes_m):
            self._move('SEEK', tick)
        elif self.state == 'SEEK' and image.lid_pull_N >= p['fine_contact_N']:
            self.proof_since = tick
            self._move('PROOF', tick)
        elif self.state == 'PROOF':
            relative = abs(image.lid_relative_z_m-self.baseline[1])
            self.maximum_relative_motion = max(self.maximum_relative_motion, relative)
            body_shift = math.dist(image.body_position_m, self.baseline[0])
            if body_shift > p['maximum_body_displacement_m'] or image.deck_load_kg < p['minimum_deck_weight_fraction']*self.gross:
                self._finish('INDETERMINATE', 'body_moved_or_support_lost', tick)
            elif image.lid_tag != self.lid or relative > p['maximum_relative_displacement_m'] or image.lid_gap_m > p['maximum_relative_displacement_m']:
                self._finish('REJECT', 'lid_relative_separation', tick)
            elif image.fine_z_m >= p['fine_stroke_m']-p['fine_hardstop_margin_m']:
                self._finish('INDETERMINATE', 'fine_axis_hardstop', tick)
            else:
                qualified = (abs(image.lid_pull_N-p['proof_force_N']) <= p['proof_force_tolerance_N']
                             and abs(image.fine_velocity_m_s) <= .001
                             and image.body_speed_m_s <= p['maximum_body_speed_m_s'])
                if qualified:
                    if self.qualified_since is None:
                        self.qualified_since = tick
                        self.hold_samples = 0
                        self.force_range = [math.inf, -math.inf]
                    self.hold_samples += 1
                    self.force_range = [min(self.force_range[0], image.lid_pull_N), max(self.force_range[1], image.lid_pull_N)]
                    if tick-self.qualified_since >= round(p['proof_hold_s']*600):
                        if self.outside_seated:self._finish('INDETERMINATE', 'retained_lid_outside_seated_domain', tick)
                        else:self._finish('PASS', 'measured_contact_proof', tick)
                else:
                    self.qualified_since = None
        elif self.state == 'FINE_HOME' and abs(image.fine_z_m) < p['fine_position_tolerance_m']:
            self._move('UNHOOK', tick)
        elif self.state == 'UNHOOK' and max(image.hook_strokes_m) < eps:
            self._move('RAISE', tick)
        elif self.state == 'RAISE' and abs(image.coarse_z_m) < eps:
            self._move('PARK', tick)
        elif self.state == 'PARK' and abs(image.gantry_y_m) < eps:
            self._move('UNCLAMP', tick)
        elif self.state == 'SCRAP_LIFT' and abs(image.coarse_z_m) < eps and abs(image.fine_z_m) < p['fine_position_tolerance_m']:
            self._move('SCRAP_TRAVEL', tick)
        elif self.state == 'SCRAP_TRAVEL' and abs(image.gantry_y_m) < eps:
            self._move('SCRAP_LOWER', tick)
        elif self.state == 'SCRAP_LOWER' and abs(image.coarse_z_m-p['scrap_release_coarse_z_m']) < eps:
            self._move('SCRAP_RELEASE', tick)
        elif self.state == 'SCRAP_RELEASE':
            landed = max(abs(v) for v in image.hook_strokes_m) < eps and image.scrap_count >= self.scrap_before+1
            self.scrap_since = (tick if self.scrap_since is None else self.scrap_since) if landed else None
            if self.scrap_since is not None and tick-self.scrap_since >= round(p['scrap_settle_s']*600):
                self.events.append({'tick': tick, 'event': 'reported_lid_scrapped', 'item_id': self.item, 'lid_id': self.lid,
                                    'scrap_count': image.scrap_count, 'physical_custody_not_inferred': True})
                self._move('SCRAP_RAISE', tick)
        elif self.state == 'SCRAP_RAISE' and abs(image.coarse_z_m) < eps:
            self._move('UNCLAMP', tick)
        elif self.state == 'UNCLAMP' and max(image.clamp_strokes_m) < eps:
            self.scrap_reserved = False
            self._move('READY_UNLOAD', tick)
        if self.state not in ('IDLE', 'READY_UNLOAD', 'FAULT_HELD'):
            timeout = p['seek_timeout_s'] if self.state == 'SEEK' else (p['proof_timeout_s'] if self.state == 'PROOF' else p['phase_timeout_s'])
            if tick-self.state_since > round(timeout*600):
                self._finish('INDETERMINATE', ('reject_recovery_timeout:' if self.state.startswith('SCRAP_') else 'phase_timeout:')+self.state, tick)
        closed = self.state not in ('IDLE', 'UNCLAMP', 'READY_UNLOAD')
        docked = self.state in ('DOCK', 'LOWER', 'HOOK', 'SEEK', 'PROOF', 'FINE_HOME', 'UNHOOK', 'RAISE', 'SCRAP_LIFT')
        lowered = self.state in ('LOWER', 'HOOK', 'SEEK', 'PROOF', 'FINE_HOME', 'UNHOOK', 'SCRAP_LOWER', 'SCRAP_RELEASE')
        hooked = self.state in ('HOOK', 'SEEK', 'PROOF', 'FINE_HOME', 'FAULT_HELD', 'SCRAP_LIFT', 'SCRAP_TRAVEL', 'SCRAP_LOWER')
        mode = 'SEEK' if self.state == 'SEEK' else ('FORCE' if self.state == 'PROOF' else ('HOLD' if self.state == 'FAULT_HELD' else 'HOME'))
        target = min(p['proof_force_N'], max(0.,(tick-self.proof_since)/600)*p['pull_ramp_N_s']) if self.state == 'PROOF' else 0.
        self.last_command = {'clamp_close': closed, 'gantry_dock': docked, 'coarse_lower': lowered,
                             'gantry_y_target_m':self.dock_target,
                             'hooks_close': hooked, 'fine_mode': mode, 'pull_target_N': target,
                             'hold_all': self.state == 'FAULT_HELD', 'state': self.state,
                             'coarse_z_target_m': p['scrap_release_coarse_z_m'] if self.state in ('SCRAP_LOWER', 'SCRAP_RELEASE') else None}
        return self.last_command

    def summary(self):
        return {'state': self.state, 'item_id': self.item, 'lid_id': self.lid,
                'verdict': self.verdict, 'reason': self.reason, 'hold_samples': self.hold_samples,
                'qualified_since_tick': self.qualified_since,
                'measured_force_range_N': self.force_range if self.hold_samples else None,
                'maximum_relative_displacement_m': self.maximum_relative_motion,
                'scrap_reserved': self.scrap_reserved, 'recovery_qualified': False,
                'reject_recovery_declared': bool(self.plan.get('reject_recovery')), 'scrap_count_before': self.scrap_before}
