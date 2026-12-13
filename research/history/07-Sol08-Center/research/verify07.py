"""Independent cross-checks and causal perturbation tests."""
from collections import Counter
import hashlib,json,math,unittest
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

from archive06 import records
from archive07 import cohorts
from check06 import polygon_iou
from evaluate07 import grade
from io_data import ROOT,mini,dump,load
from sensors07 import SweepIndex,lidar,origin
from motion06 import forecasts
from tracker07 import walk,long_candidate
from n1_02b.contract import yaw_from_quat,quat_from_yaw


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds=mini()
        cls.timeline=SweepIndex()
        cls.box=((0.,0.,1.),(1.8,4.5,1.6),(1.,0.,0.,0.))

    def test_round_trip_origin_and_yaw(self):
        s=self.ds["scene-0103"]
        f=s["frames"][8]
        a=Rotation.from_quat(f["calib"]["rotation"],scalar_first=True)
        b=Rotation.from_quat(f["ego"]["rotation"],scalar_first=True)
        p=np.array([1.,-4.,2.])
        xyz=b.apply(a.apply(p))+origin(f)
        np.testing.assert_allclose(a.inv().apply(b.inv().apply(xyz-origin(f))),p,atol=1e-10)
        self.assertAlmostEqual(yaw_from_quat(quat_from_yaw(-.5)),-.5)
        raw=np.fromfile(Path(s["root"])/f["path"],dtype="<f4").reshape(-1,5)[:64,:3]
        np.testing.assert_allclose((b*a).apply(raw)+origin(f),lidar(s,f)[:64],atol=1e-8)

    def test_sweep_mutation_causal_and_no_cross_track(self):
        s=self.ds["scene-0103"]; f=s["frames"]
        _,hist,_,_=cohorts(self.ds)
        c=next(v for v in hist.values() if v["scene"]=="scene-0103")
        a=c["a"]; b=c["anchors"][str(a)]
        view={"root":s["root"],"truth":{"wrong labels":12}}
        batch=f[a:a+5]
        future=[dict(p) for p in batch]
        future[-1]["path"]="missing"
        for m in ("T2","B1","T20","T20-time"):
            actual=walk(view,batch,b,m,self.timeline)[0]
            self.assertEqual(actual[:-1],walk(view,future,b,m,self.timeline)[0][:-1])
        start=[(a,f[a]["ts"],b)]
        clock=[(i,f[i]["ts"]) for i in range(a+1,a+5)]
        q=forecasts(start,clock)
        mutated_guess=([1000,5000,10],b[1],b[2])
        later=[*start,(a+4,f[a+4]["ts"],mutated_guess)]
        self.assertEqual(q,forecasts(later[:1],clock))

    def test_i_locked_endpoints_and_hidden_labels(self):
        s=self.ds["scene-0103"]
        _,hist,_,_=cohorts(self.ds)
        c=next(v for v in hist.values() if v["scene"]=="scene-0103")
        a=c["a"]; t=s["truth"][c["track"]]
        left,right=t[a][0],t[a+4][0]
        frames=s["frames"][a:a+5]
        fallback=[dict(f=i,box=left) for i in range(a+1,a+4)]
        left_serial=json.dumps(left); right_serial=json.dumps(right)
        f=lambda truth:long_candidate(dict(root=s["root"],truth=truth),frames,left,right,fallback)
        self.assertEqual(f(t),f({"4":"fake"}))
        self.assertEqual((left_serial,right_serial),(json.dumps(left),json.dumps(right)))


def independent():
    digest=hashlib.sha256()
    n=0; err=0.; checked=Counter()
    for section in ("roll","pairs","intervals"):
        path=ROOT/"results"/(section+"-scores.jsonl.gz")
        for j,r in enumerate(records(path)):
            assert r["ok"]==bool(r.get("xyz",1e9)<=.30 and r.get("yaw",180)<=5 and r["iou"]>=.70)
            if j%431 or not r["ref"] or r["geometry"] is None:
                continue
            def convert(b):
                return b[0],b[1],quat_from_yaw(yaw_from_quat(b[2]))
            a,b=map(convert,(r["geometry"],r["ref"]))
            value=polygon_iou(a,b)
            err=max(err,abs(grade(a,b)["iou"]-value));n+=1
            checked[section]+=1
    assert err<1e-8
    for section in ("pairs","intervals","roll"):
        if section=="roll":
            continue
        archived={r["id"]:r for r in records(ROOT/"results"/(section+"-predictions.jsonl.gz"))}
        for row in records(ROOT/"scratch/repeat"/(section+"-predictions.jsonl.gz")):
            def clean(d):
                if isinstance(d,dict): return {k:clean(v) for k,v in d.items() if k!="ms"}
                if isinstance(d,list): return list(map(clean,d))
                return d
            assert clean(row)==clean(archived[row["id"]])
            digest.update(json.dumps(clean(row),sort_keys=True).encode())
    dump(ROOT/"results/verification.json",dict(independent_box_samples=n,independent_by_task=checked,max_iou_error=err,
          rerun_requests=14,non_timing_sha256=digest.hexdigest()))

if __name__=="__main__":
    import sys
    if "--independent" in sys.argv:
        independent()
    else:
        unittest.main(verbosity=2)
