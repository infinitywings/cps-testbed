"""Measurement-only package precheck; no fastener or private inventory input."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class WeighReading:
    body_id: str|None=None
    indexed: bool=False
    stopped: bool=False
    gross_kg: float=0.
    lid_present: bool=False


class WeighControl:
    def __init__(self,nominal_gross,tolerance,settle_s):
        self.nominal=nominal_gross;self.tolerance=tolerance;self.settle_ticks=round(settle_s*600)
        if any(not math.isfinite(v) or v<=0 for v in (nominal_gross,tolerance,settle_s)):
            raise ValueError('Positive finite scale settings required')
        self.item=None;self.since=None;self.samples=[];self.claims={};self.last_tick=-1

    def step(self,tick,image):
        if (type(tick) is not int or tick<=self.last_tick or not isinstance(image,WeighReading)
                or not math.isfinite(image.gross_kg) or any(type(v) is not bool for v in (image.indexed,image.stopped,image.lid_present))):
            raise ValueError('Invalid scale input or scan')
        self.last_tick=tick
        if not image.body_id or not image.indexed or not image.stopped:
            self.item=None;self.since=None;self.samples=[];return False
        if image.body_id in self.claims:return True
        if self.item!=image.body_id:self.item=image.body_id;self.since=tick;self.samples=[]
        self.samples.append((image.gross_kg,image.lid_present))
        if tick-self.since<self.settle_ticks:return False
        mean=sum(v[0] for v in self.samples)/len(self.samples)
        self.claims[self.item]={'tick':tick,'reported_gross_kg':mean,'reported_lid_present':all(v[1] for v in self.samples),
            'precheck_ok':abs(mean-self.nominal)<=self.tolerance and all(v[1] for v in self.samples)}
        # Both accepted and flagged packages must reach the downstream handling
        # boundary for real good/reject routing; no shipment is credited here.
        return True
