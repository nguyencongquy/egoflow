"""Check headline counts directly from emitted score rows."""
from collections import Counter,defaultdict
import argparse
import gzip
import json
from pathlib import Path

def data(path):
    with gzip.open(path,"rt") as f:
        yield from map(json.loads,f)

def audit(root):
    stats=defaultdict(Counter)
    segments=defaultdict(list)
    for r in data(root/"scores-frames.jsonl.gz"):
        c,n=r["condition"],r["method"]
        key=(c,n)
        s=stats[key]
        s["total"]+=1
        assert r["ok"]==(r["xyz"]<=.30 and r["yaw"]<=5 and r["iou"]>=.70)
        s["strict"]+=r["ok"]
        s["proposed"]+=r["proposed"]
        s["missing"]+=r["missing"]
        s["proposed_but_strict_fail"]+=r["proposed"] and not r["ok"]
        s["rescued_A"]+=r["ok"] and not r["A_ok"]
        s["broken_A"]+=not r["ok"] and r["A_ok"]
        segments[key,r["case"]].append(r["ok"])
    for (key,_),vals in segments.items():
        stats[key]["whole"]+=all(vals)
        stats[key]["intervals"]+=1
    for k,(n,s,w) in {
        ("clean","A"):(1253,795,94),("clean","B0"):(1253,837,97),
        ("noise","A"):(1253,302,13),("noise","B0"):(1253,333,14),
        ("clean","B4-smooth"):(1253,860,96),("stress_clean","B0"):(1141,850,77),
        ("stress_clean","B4-smooth"):(1141,848,76),
        ("stress_noise","B0"):(1141,338,12),("stress_noise","B4-smooth"):(1141,356,11)
    }.items():
        assert tuple(stats[k][col] for col in ("total","strict","whole"))==(n,s,w)
    print(json.dumps([dict(condition=c,arm=m,**vals) for (c,m),vals in sorted(stats.items())],indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path,nargs="?",default=Path(__file__).resolve().parents[1]/"results/full")
    audit(p.parse_args().root)
