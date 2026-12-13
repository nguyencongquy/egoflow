"""Inference adapters and evaluator utilities for isolated research."""
import math
import numpy as np
import motion06
from motion06 import StepTracker
from n1_02b.contract import quat_mul,quat_from_yaw,yaw_from_quat,wrap_angle_rad
from n1_02b.independent_scorer import score_box_pair
from io_data import ROOT
from sensors07 import lidar,origin
from tracker07 import places
from registration08 import register_box
from evaluate07 import grade
from run07 import encode
from archive06 import records

S07=ROOT.parent/"EgoFlow-Sol07-First-Step-20261213T052758+0700"

def independent(a,b):
    if a is None or b is None: return None
    def pack(x): return dict(zip(("center_xyz","size_wlh","rotation_wxyz"),x))
    return score_box_pair(pack(a),pack(b))

def step(state,f,points,mode,first,trace=False):
    audit={} if trace else None
    dt=min(abs(f["ts"]-state.time)/1e6,.65)
    def call(b,p,s,priors,**kw):
        if first:
            priors=places(state.current,dt)
        return register_box(b,p,s,priors,**kw,audit=audit,corridor=first,mode=mode,directional_dt=dt,
                            hold=(np.asarray(state.current[0][:2]),yaw_from_quat(state.current[2])))
    previous=motion06.register_box
    motion06.register_box=call
    try:
        box,_,d=state.step(f["ts"],points,origin(f) if points is not None else None)
    finally:
        motion06.register_box=previous
    if d.get("reason")=="association_guard":
        box=state.current
    return dict(frame=f["idx"],box=box,diag=d,trusted=state.current if state.time==f["ts"] else None,
                audit=audit,clock=f["ts"],latest=f.get("lidar_ts",f["ts"]))

def single(scene,frames,box,mode,trace=False):
    a,b=frames
    return step(StepTracker([(a["idx"],a["ts"],box)],lidar(scene,a)),b,lidar(scene,b),mode,True,trace)

def pose_at(anchor, xy, yaw):
    z=anchor[0][2]
    return [(*xy,z),anchor[1],quat_mul(quat_from_yaw(wrap_angle_rad(yaw-yaw_from_quat(anchor[2]))),anchor[2])]

def delta_yaw(a,b):
    return abs(wrap_angle_rad(yaw_from_quat(a[2])-yaw_from_quat(b[2])))
