"""Q502 loading control with the inspection hand-off (moved verbatim from native_q502.py on 10 November 2026, so
that it can run outside Isaac; native_q502 re-exports it)."""
from .handling import HandlingControl


class InspectHandlingControl(HandlingControl):
    def step(self, tick, image):
        if self.state in ('Q_SAFE', 'WAIT_PROOF'):
            if tick <= self.last_tick:
                raise ValueError('Nonmonotone handling scan')
            self.last_tick = tick
            if self.state == 'Q_SAFE' and image.motion_token == self.token() and image.motion_done:
                self._move('WAIT_PROOF', tick)
            if self.state == 'Q_SAFE' and tick-self.state_since > round((self.plan['motion_durations_s']['Q_SAFE']+self.plan['motion_timeout_extra_s'])*600):
                self.fault('phase_timeout:Q_SAFE', tick)
            return {'state': self.state, 'item_id': self.item, 'lane': self.lane,
                    'motion': 'Q_SAFE' if self.state == 'Q_SAFE' else None,
                    'motion_token': self.token(), 'grip_mode': 'OPEN', 'fault': self.fault_reason}
        command = super().step(tick, image)
        if self.state == 'HOLD_Q':
            self._move('Q_SAFE', tick)
            command.update(state=self.state, motion='Q_SAFE', motion_token=self.token(), grip_mode='OPEN')
        return command
