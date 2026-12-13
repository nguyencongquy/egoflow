"""Numerical and policy-boundary tests for SOL05."""
import itertools
import math
import unittest
from pathlib import Path

import numpy as np

from lattice05 import Hyp, make
from viterbi05 import decode, emit, legacy_decode, trace
from io_data import mini, special_cases
from run05 import geometry_run


def fixture(seed):
    r=np.random.default_rng(seed)
    t=np.r_[0,np.cumsum(r.uniform(.35,.65,4))]
    layers=[[Hyp("left",0,0,3.12,0)]]
    for i in range(1,4):
        layers.append([Hyp("prior",i,0,3.13,2.4),Hyp("a",i+r.normal(0,.3),0,-3.13,.4,8,2),
                       Hyp("b",i+r.normal(0,.3),.5,3.1,.8,9,1,.7)])
    layers.append([Hyp("right",4,0,-3.12,0)])
    return layers,t


def brute(layers,t,mode):
    middle=[list(range(len(c))) if mode=="legacy" else [-1,*range(1,len(c))] for c in layers[1:-1]]
    out=[]
    for vals in itertools.product(*middle):
        path=(0,*vals,0)
        if mode!="legacy":
            idx=[i for i,h in enumerate(path) if h>=0]
            if not any(v>0 for v in vals) or any(b-a>4 or b-a>1 and t[b]-t[a]>2.25 or
                np.linalg.norm(layers[a][path[a]].xy-layers[b][path[b]].xy)>24*(t[b]-t[a])
                for a,b in itertools.pairwise(idx)):
                continue
        out.append((sum(row["sum"] for row in trace(layers,t,path,mode)),path))
    return sorted(out)[:2]


class Tests(unittest.TestCase):
    def test_exact_top_two_random(self):
        for seed in range(32):
            for mode in ("legacy","quadratic","huber"):
                layers,t=fixture(seed)
                if seed==0:
                    layers[2]=layers[2][:1] # missing return in revised arm
                actual=legacy_decode(layers,t) if mode=="legacy" else decode(layers,t,mode)
                expected=brute(layers,t,mode)
                self.assertEqual([v for _,v in actual],[v for _,v in expected])
                np.testing.assert_allclose([c for c,_ in actual],[c for c,_ in expected],atol=1e-12)

    def test_reversal(self):
        for mode in ("legacy","quadratic","huber"):
            for seed in range(12):
                layers,t=fixture(seed)
                f=lambda a,b:legacy_decode(a,b) if mode=="legacy" else decode(a,b,mode)
                pair=f(layers,t)
                rev=f(layers[::-1],t[::-1])
                self.assertEqual(pair[0][1],rev[0][1][::-1])
                self.assertAlmostEqual(pair[0][0],rev[0][0],places=12)

    def test_tie_and_physical_brake(self):
        layers,t=fixture(0)
        layers[1][2]=layers[1][1]
        expected=brute(layers,t,"huber")
        self.assertEqual(decode(layers,t,"huber"),expected)
        layers[2]=layers[2][:1]
        paths=decode(layers,t,"quadratic")
        self.assertTrue(paths)
        self.assertEqual(paths[0][1][2],-1)
        t=np.array([0.,.45,.93,1.46,2.02])
        for direction in (-1,1):
            start=[0,1.5,2.5,3,3.1]
            for i in (1,2,3):
                layers[i]=[Hyp("prior",i,0,3.13,2.4),
                           Hyp("observed",start[i],direction*.12*i,3.14 if i==1 else -3.13,.2,12,2)]
            self.assertEqual(decode(layers,t,"huber")[0][1],brute(layers,t,"huber")[0][1])

    def test_anchors_never_emitted(self):
        layers,t=fixture(2)
        prior=[((i,0.,0.1),(1.8,4.,1.7),(1,0,0,0)) for i in range(5)]
        for mode in ("legacy","huber"):
            paths=legacy_decode(layers,t) if mode=="legacy" else decode(layers,t,mode)
            pred,info=emit(layers,paths,t,prior,np.array([1.8,4,1.7]),mode,True)
            self.assertTrue(set(pred)<={1,2,3})
            self.assertTrue(set(info["raw"])<={1,2,3})

    def test_hidden_labels_do_not_change_policy(self):
        ds=mini({"scene-0103"})
        c=next(x for x in special_cases(ds) if x["id"]=="case-04")
        c=c|dict(condition="manual")
        s=ds[c["scene"]]
        other={**s,"truth":{"bad":{"irrelevant":(1e9,1e9,1e9)}}}
        l,r=[geometry_run(c,x) for x in (s,other)]
        self.assertEqual(l["proposals"],r["proposals"])
        self.assertEqual(l["decisions"],r["decisions"])
        self.assertEqual(l["review"],r["review"])


if __name__=="__main__":
    unittest.main(verbosity=2)
