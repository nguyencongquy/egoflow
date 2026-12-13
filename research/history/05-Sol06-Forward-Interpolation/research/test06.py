"""Regression, causal-boundary and geometry tests for SOL06."""
import math
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from motion06 import expand, forecasts, native, stream, StepTracker
from lidar_tracking import plane_ground
from io_data import mini,special_cases
from run06 import infer
from n1_02b.contract import yaw_from_quat

BOX=((0.,0.,1.),(1.8,4.2,1.6),(1.,0.,0.,0.))

def stamped(i,t,x,yaw=0.):
    return i,t,expand(BOX,(x,0.,1.),math.radians(yaw))


class Tests(unittest.TestCase):
    def test_native_preview_and_bounds(self):
        a=[stamped(0,0,0),stamped(4,2_000_000,4)]
        t=[(5,2_470_000),(6,2_980_000),(7,3_490_000),(8,4_000_001),(9,4_500_000)]
        self.assertEqual(list(native(a,t)[0]),[5,6,7])
        self.assertEqual(native(a[:1],[(1,500000)])[0][1],a[0][2])
        f=forecasts(a,t)
        self.assertEqual(f["A-uncapped"][9][0][0],(9.,0.,1.))
        self.assertIsNone(f["Damped-capped"][8][0])

    def test_braking_and_reverse(self):
        a=[stamped(0,0,0),stamped(1,500_000,2),stamped(2,1_000_000,2.5)]
        t=[(i,i*500_000) for i in range(3,15)]
        b=[row[0][0][0] for row in forecasts(a,t)["Damped"].values()]
        self.assertTrue(all(x<=y+1e-9 for x,y in zip(b,b[1:])))
        self.assertAlmostEqual(b[-1],b[-2])
        rev=[stamped(0,0,0),stamped(1,500_000,-2)]
        self.assertLess(forecasts(rev,[(2,1_000_000)])["Damped"][2][0][0][0],-2)

    def test_turn_wrap(self):
        a=[stamped(0,0,0,179),stamped(1,1_000_000,1,-179)]
        res=forecasts(a,[(2,2_200_000)])["Damped"][2][0]
        self.assertAlmostEqual(math.degrees(yaw_from_quat(res[2])),-176.6,places=5)

    def test_missing_and_ground(self):
        t=StepTracker([stamped(0,0,0)],None)
        for i in (1,2,3):
            b,g,d=t.step(i*500_000,None,None)
            self.assertEqual(b,g)
            self.assertEqual(b[0],BOX[0])
        self.assertEqual(d["state"],"lost_review")
        b,g,why=plane_ground(dict(center_xyz=BOX[0],size_wlh=BOX[1],rotation_wxyz=BOX[2]),np.array([[3.,0.,0.]]))
        self.assertFalse(g)

    def test_stationary_under_ego_and_leakage(self):
        ds=mini({"scene-0103","scene-0655"})
        s=ds["scene-0655"]
        r=next(c for c in special_cases(ds) if c["id"]=="0655")
        a=0
        before=dict(a=a,b=8,anchors={a:r["anchors"][0]},category="vehicle.car",panel="cold")
        changed=dict(root=s["root"],frames=[dict(f) for f in s["frames"]],truth={"unreachable":42})
        for i in range(5,9):
            changed["frames"][i]["path"]="missing"
            changed["frames"][i]["ego"]={"translation":[999,999,999],"rotation":[1,0,0,0]}
        u=infer(before,s,True); v=infer(before,changed,True)
        self.assertEqual(u["P"],v["P"])
        for arm in u["T"]:
            self.assertEqual(u["T"][arm][:4],v["T"][arm][:4])
        p=u["P"]["hold"][0]["box"]
        f=s["frames"][4]
        world=np.asarray(p[0])
        ego=Rotation.from_quat(f["ego"]["rotation"],scalar_first=True)
        local=ego.inv().apply(world-f["ego"]["translation"])
        np.testing.assert_allclose(ego.apply(local)+f["ego"]["translation"],world)
        r=next(c for c in special_cases(ds) if c["id"]=="case-04")
        req=dict(panel="I-named",a=r["left"],b=r["right"],category=r["category"],anchors=r["anchors"])
        real=ds[r["scene"]]
        hidden=dict(root=real["root"],frames=[dict(f) for f in real["frames"]],truth={"wrong_labels":[1,2]})
        for f in hidden["frames"]:
            if not req["a"]<=f["idx"]<=req["b"]:
                f.update(path="missing",ego={"translation":[1e8,0,0],"rotation":[1,0,0,0]})
        self.assertEqual(infer(req,real,True),infer(req,hidden,True))

    def test_lane_change_and_template_reject(self):
        def shape(x,y):
            return ((x,y,1.),BOX[1],BOX[2])
        history=[(0,0,shape(0.,0.)),(1,450_000,shape(2.,.2)),(2,1_000_000,shape(4.,.8))]
        p=forecasts(history,[(3,1_470_000)])["Damped"][3][0]
        self.assertEqual(p[1],BOX[1])
        self.assertGreater(p[0][1],.8)
        t=StepTracker(history,None)
        distant=dict(center_xyz=(50.,60.,1.),size_wlh=BOX[1],rotation_wxyz=BOX[2])
        with patch("motion06.register_box",return_value=(distant,True,"face_registration",.99,40)):
            box,_,d=t.step(1_470_000,np.zeros((100,3)),np.zeros(3))
        self.assertEqual(d["state"],"forecast_only")
        self.assertEqual(t.current,history[-1][2])
        self.assertNotEqual(box[0],distant["center_xyz"])

    def test_slope(self):
        w,l,h=BOX[1]
        local=[]
        for x in np.arange(-3.55,3.6,.25):
            for y in np.arange(-2.65,2.7,.25):
                if .35<max(abs(x)-l/2,abs(y)-w/2)<1.8:
                    local.append((x,y,.30+.04*x))
                elif abs(x)<l/2-.25 and abs(y)<w/2-.25:
                    local.append((x,y,.82+.04*x))
        b,accepted,_=plane_ground(dict(center_xyz=BOX[0],size_wlh=BOX[1],rotation_wxyz=BOX[2]),np.asarray(local),cap=.25)
        self.assertTrue(accepted)
        self.assertAlmostEqual(b["center_xyz"][2],1.10,places=2)

    def test_restart_exact_origin(self):
        a=[stamped(0,0,0),stamped(16,8_000_000,25)]
        fm=[(17,8_500_000)]
        line=forecasts(a,fm)["A"][17][0]
        self.assertAlmostEqual(line[0][0],25+25*.5/8)
        self.assertEqual(a[-1][2][0],(25,0.,1.))
        # A previous state cannot overwrite the immutable human restart seed.
        self.assertEqual(StepTracker(a,None).current,a[-1][2])


if __name__=="__main__":
    unittest.main(verbosity=2)
