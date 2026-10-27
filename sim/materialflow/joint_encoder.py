"""Declared joint-encoder rate instrument; no motor or payload authority."""
import math


class JointEncoderRate:
    def __init__(self,dt_s,joints=6):
        if isinstance(dt_s,bool) or not isinstance(dt_s,(int,float)) or not math.isfinite(dt_s) or dt_s<=0:raise ValueError('Positive canonical encoder period required')
        if type(joints) is not int or joints<1:raise ValueError('Positive encoder channel count required')
        self.dt=dt_s;self.joints=joints;self.previous=None;self.frame=None

    def update(self,frame,positions):
        if type(frame) is not int or frame<0 or len(positions)!=self.joints or any(not math.isfinite(float(v)) for v in positions):raise ValueError('Finite canonical encoder sample required')
        if self.frame is not None and frame!=self.frame+1:raise ValueError('Joint encoder sampling discontinuity')
        current=tuple(float(v) for v in positions)
        value=tuple((a-b)/self.dt for a,b in zip(current,self.previous)) if self.previous is not None else None
        self.previous=current;self.frame=frame;return value
