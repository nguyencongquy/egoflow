"""Temporal and geometry regression tests for the isolated workflow."""
import hashlib,json,math,unittest
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from common08 import S07,independent
from archive06 import records
from archive07 import cohorts
from io_data import ROOT,load,mini
from sensors07 import lidar,origin
from tracker08 import stream,bilateral
from n1_02b.contract import quat_from_yaw

class StudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds=mini()
        _,hist,_,_=cohorts(cls.ds)
        cls.example=next(r for r in hist.values() if r["scene"]=="scene-0103")
        cls.s=cls.ds[cls.example["scene"]]
        cls.a=cls.example["a"]
        cls.frames=cls.s["frames"][cls.a:cls.a+6]
        cls.anchor=cls.example["anchors"][str(cls.a)]

    def test_future_packet_identity_and_evaluator_tags(self):
        changed=[dict(f) for f in self.frames]
        changed[-1]["path"]="absent"
        view=dict(root=self.s["root"],truth={"altered":True},ident="another",num_lidar_pts=-1,group="changed")
        for m in ("guard","rank","baseline"):
            expect=stream(self.s,self.frames,self.anchor,m)[0]
            observed=stream(view,changed,self.anchor,m)[0]
            self.assertEqual(expected_subset(expect),expected_subset(observed))

    def test_locked_endpoints_and_hidden_interior(self):
        right=self.s["truth"][self.example["track"]][self.a+5][0]
        fallback=[dict(frame=f["idx"],box=self.anchor) for f in self.frames[1:-1]]
        original=json.dumps((self.anchor,right))
        one=bilateral(self.s,self.frames,self.anchor,right,fallback)
        swapped=bilateral(dict(root=self.s["root"],truth={"different":"labels"}),self.frames,self.anchor,right,fallback)
        self.assertEqual(one,swapped)
        self.assertEqual(original,json.dumps((self.anchor,right)))
        self.assertEqual([r["frame"] for r in one],[f["idx"] for f in self.frames[1:-1]])

    def test_future_anchor_cannot_change_forecast_or_tracking(self):
        from fixture08 import replay
        example=load(ROOT/"inputs/two-anchors-example.json")
        result=replay(example)
        example=load(ROOT/"inputs/two-anchors-example.json")
        b=str(example["b"])
        changed=example["anchors"][b]
        changed[0][0]+=10.
        second=replay(example)
        self.assertEqual(result["P"],second["P"])
        self.assertEqual(result["T"],second["T"])
        self.assertEqual(result["seal"],second["seal"])
        self.assertNotEqual(result["endpoints"],second["endpoints"])

    def test_yaw_wrap_directed(self):
        choose=lambda angle:((0.,0.,1.),(1.8,4.4,1.5),quat_from_yaw(angle))
        a,b=choose(math.pi-.02),choose(-math.pi+.02)
        result=independent(a,b)
        self.assertLess(result.yaw_err_deg,3)
        self.assertTrue(result.pass_c10_strict)
        self.assertFalse(independent(a,choose(0)).pass_c10_strict)

    def test_rotating_ego_and_sensor_origin(self):
        f=self.frames[0]
        raw=np.fromfile(Path(self.s["root"])/f["path"],dtype="<f4").reshape(-1,5)[:100,:3]
        c,e=(Rotation.from_quat(f[key]["rotation"],scalar_first=True) for key in ("calib","ego"))
        expected=e.apply(c.apply(raw))+origin(f)
        np.testing.assert_allclose(expected,lidar(self.s,f)[:100],atol=1e-9)

    def test_missing_scan_keeps_anchor(self):
        copy=[self.frames[0],dict(self.frames[1],path="not-present")]
        for mode in ("rank","guard"):
            row=stream(self.s,copy,self.anchor,mode)[0][0]
            self.assertEqual(json.dumps(row["box"]),json.dumps(self.anchor))
            self.assertIsNone(row["trusted"])

def expected_subset(rows):
    return [{k:v for k,v in r.items() if k!="audit"} for r in rows[:-1]]

if __name__=="__main__":
    unittest.main(verbosity=2)
