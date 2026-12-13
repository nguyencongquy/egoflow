"""Evaluator-only component substitutions for remaining named-case errors."""
import numpy as np
import adaptive04 as old
from io_data import ROOT, dump, mini
from run05 import read
from run_adaptive04 import score
from n1_02b.contract import yaw_from_quat
from viterbi05 import rot_with_yaw

def study():
    p=ROOT/"results/named"
    output=[]
    scene=mini({'scene-0103'})['scene-0103']
    for r in read(p/"scores-frames.jsonl.gz"):
        if r["case"] not in ("case-03","case-04") or r["method"] not in ("A","B0","B3","B4-smooth"):
            continue
        c,d,q=r["box"]
        a,w,u=r["ref"]
        trials={
            "measured":r["box"],
            "replace_xy":((a[0],a[1],c[2]),d,q),
            "replace_z":((c[0],c[1],a[2]),d,q),
            "replace_size":(c,w,q),
            "replace_yaw":(c,d,rot_with_yaw(q,yaw_from_quat(u))),
            "replace_size_z":((c[0],c[1],a[2]),w,q),
            "replace_size_z_yaw":((c[0],c[1],a[2]),w,rot_with_yaw(q,yaw_from_quat(u))),
        }
        terrain=None
        if r['case']=='case-04' and r['frame']==12 and r['method']=='B3':
            cloud=old.read_scan(scene['root'],scene['frames'][12])
            delta,n=old.road_adjust(cloud,np.array(c),np.array(d),yaw_from_quat(q))
            terrain=dict(proposed_z_delta=delta,support_points=n)
        output.append(dict(case=r["case"],method=r["method"],frame=r["frame"],
                           z_m=c[2]-a[2],terrain=terrain,size_diff=[x-y for x,y in zip(d,w)],
                           metrics={k:score(v,r["ref"],"vehicle.car") for k,v in trials.items()}))
    dump(p/"posthoc-geometry-oracles.json",output)
if __name__=="__main__":
    study()
