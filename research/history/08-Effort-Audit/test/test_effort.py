import unittest,json,csv,math
from pathlib import Path
from effort import session,analyze,union,load_jsonl
from quality_gate import quality

ROOT=Path(__file__).resolve().parents[1]
MOCK=ROOT/"test/mock"
class EffortTests(unittest.TestCase):
    def setUp(self):
        self.events=load_jsonl(MOCK/"events.jsonl")
        self.quality=load_jsonl(MOCK/"quality.jsonl")
        with (MOCK/"assignments.csv").open() as fd:self.assignments=list(csv.DictReader(fd))
    def test_dedup_exclusion_and_capped_failures(self):
        r=analyze(self.events,self.quality,self.assignments,{},10000)
        self.assertFalse(r["is_measured_human_time"])
        a,b=sorted(r["attempts"],key=lambda x:x["tool"])
        self.assertEqual(a["manual_actions"],8)
        self.assertEqual(a["capped_to_acceptance_s"],10)
        self.assertEqual(b["edited_track_frames"],2)
        self.assertEqual(b["excluded_s"],.3)
        self.assertEqual(b["system_wait_s"],.9)
        self.assertEqual(b["comparable_s"],6.7)
    def test_duplicate_round_conflict(self):
        e=dict(self.events[0],action="fail")
        r=analyze(self.events+[e],self.quality,self.assignments,{},10000)
        self.assertTrue(r["invalid"])
    def test_unverified_missing_assignments(self):
        r=analyze(self.events[:15],self.quality,self.assignments,{},10000)
        self.assertFalse(r["parity_verified"])
        self.assertTrue(r["missing_assignments"])
    def test_quality_stable_identity_and_outside(self):
        g=dict(center_xyz=[1.,2.,.8],size_wlh=[1.8,4.4,1.5],rotation_wxyz=[1.,0.,0.,0.],**{"class":"vehicle.car"})
        ref={"0":{"A":g},"1":{"A":g},"2":{}}
        p=lambda i,t:dict(g,frame=i,track_id=t,source="keyframe")
        valid=quality(ref,[p(0,"x"),p(1,"x")],{"x":"A"},True)
        self.assertTrue(valid["geometry_acceptance"])
        invalid=quality(ref,[p(0,"x"),p(0,"x"),p(1,"y"),p(2,"x")],{"x":"A"},True)
        self.assertEqual((invalid["duplicate"],invalid["missing"],invalid["outside"],invalid["unknown_tracks"]),(1,1,1,1))
        self.assertFalse(invalid["geometry_acceptance"])
    def test_assignment_no_duplicate_task_per_operator(self):
        with (ROOT/"pilot/assignments.csv").open() as fd:a=list(csv.DictReader(fd))
        self.assertEqual(len(a),len({(r["operator_code"],r["task_id"]) for r in a}))
        for r in a:
            c=[x for x in a if (x["task_id"],x["experience_band"])==(r["task_id"],r["experience_band"])]
            self.assertEqual({x["tool"] for x in c},{"CVAT","EgoFlow"})
    def test_interval_union(self):
        self.assertEqual(union([(1,4),(3,7),(10,12)]),[[1,7],[10,12]])
if __name__=="__main__":unittest.main(verbosity=2)
