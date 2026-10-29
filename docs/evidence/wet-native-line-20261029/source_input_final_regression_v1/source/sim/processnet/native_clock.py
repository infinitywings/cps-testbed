"""Native output/event stream to declared observation epochs.

Only time and the public experiment event schedule drive requests. No expected
plant outcome is read to repair control. Unexpected future time fails closed;
no rollback or timestamp relabeling is performed.
"""
import math


class NativeStepClock:
    def __init__(self,initial,scheduled_events=(),tolerance=1e-8,max_requests=16):
        self.snapshot=dict(initial);self.scheduled=tuple(scheduled_events)
        self.tolerance=tolerance;self.max_requests=max_requests;self.last_target=initial['time']
        self.total_requests=0;self.phase_requests=0

    async def advance_to(self,target,take_step):
        if not math.isfinite(target) or target<self.last_target:raise ValueError('Monotonic finite native target required')
        if target==self.last_target:return dict(self.snapshot)
        spent=0
        async def request(phase):
            nonlocal spent
            if spent>=self.max_requests:raise RuntimeError('Native epoch request budget exhausted')
            spent+=1;self.total_requests+=1
            if phase=='declared_event':self.phase_requests+=1
            row=await take_step(target,phase)
            if (not math.isfinite(row['time']) or row['time']<self.snapshot['time'] or
                    row['time']>target+self.tolerance):
                raise RuntimeError('Native step crossed the admitted observation boundary')
            self.snapshot=dict(row)
        while self.snapshot['time']<target-self.tolerance:await request('advance')
        if any(abs(target-time)<=self.tolerance for time in self.scheduled):
            await request('declared_event')
            if abs(self.snapshot['time']-target)>self.tolerance:raise RuntimeError('Declared event did not remain at its time')
        if abs(self.snapshot['time']-target)>self.tolerance:raise RuntimeError('Native epoch not reached')
        self.last_target=target;return dict(self.snapshot)
