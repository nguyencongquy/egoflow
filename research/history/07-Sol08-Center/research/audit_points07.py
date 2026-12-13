"""Audit official point counts on scoring-only vehicle boxes with the raw scan."""
from collections import defaultdict
import math
import numpy as np
from scipy.spatial.transform import Rotation
from archive07 import cohorts
from io_data import ROOT, dump, mini
from sensors07 import lidar

def main():
    ds=mini()
    _,hist,observable,universe=cohorts(ds)
    wanted=defaultdict(set)
    for r in universe:
        for i in (r["a"],r["b"]):
            wanted[r["scene"],i].add(r["track"])
    actual={}
    for (name,frame),tracks in wanted.items():
        s=ds[name]
        points=lidar(s,s["frames"][frame])
        order=points[:,0].argsort()
        points=points[order]
        for t in tracks:
            b,_,_,official=s["truth"][t][frame]
            center=np.asarray(b[0])
            radius=np.linalg.norm(b[1])/2
            lo,hi=np.searchsorted(points[:,0],[center[0]-radius,center[0]+radius])
            within=points[lo:hi]-center
            within=within[(np.abs(within[:,1:])<=radius).all(axis=1)]
            local=Rotation.from_quat(b[2],scalar_first=True).inv().apply(within)
            count=int((np.abs(local)<=np.asarray(b[1])[[1,0,2]]/2).all(axis=1).sum())
            actual[name,t,frame]=(official,count)
    same=sum(a==b for a,b in actual.values())
    def values(r):
        return [actual[r["scene"],r["track"],i] for i in (r["a"],r["a"]+1)]
    checks=[dict(id=r["id"],points=values(r)) for r in observable]
    h=[values(r) for r in hist.values()]
    verified=sum(min(x[1] for x in p["points"])>=12 for p in checks)
    dump(ROOT/"results/point-count-verification.json",dict(unique_boxes=len(actual),exact_metadata_match=same,
         observed_threshold_raw_matches=verified,hist_zero_raw=sum(p[1][1]==0 for p in h),hist_lt12_raw=sum(p[1][1]<12 for p in h),
         observable_pairs=checks))
if __name__=="__main__":
    main()
