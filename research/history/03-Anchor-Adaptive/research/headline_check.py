"""Check counts from exported rows without Studio, NumPy or training code."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path

def lines(path):
    with (gzip.open if path.suffix==".gz" else open)(path, "rt") as f:
        yield from map(json.loads, f)

def main(root):
    adaptive=defaultdict(lambda:[0,0,0,0,0])
    for r in lines(root/"results/adaptive-frames.jsonl.gz"):
        row=adaptive[r["condition"],r["method"]]
        row[0]+=int(r["ok"])
        row[1]+=1
        row[2]+=int(r["proposed"])
        row[3]+=int(r["ok"] and not r["base_ok"])
        row[4]+=int(r["base_ok"] and not r["ok"])
    for name in sorted(adaptive):
        print("Adaptive condition/method, pass, total, proposed, helped, harmed",name,adaptive[name])
    assert adaptive["clean","multi"] == [837,1253,84,43,1]
    assert adaptive["noise","multi"] == [333,1253,106,31,0]
    assert adaptive["manual","multi"] == [0,38,0,0,0]
    pooled=defaultdict(lambda:[0,0,0.])
    for r in lines(root/"full/policy-calibration-B.jsonl.gz"):
        if r["policy"]=="B-logistic-0.1":
            row=pooled[r["condition"]]
            row[0]+=r["failure"]
            row[1]+=1
            row[2]+=r["risk"]
    assert pooled["clean"][:2] == [410,2522]
    assert pooled["noise"][:2] == [1864,2348]
    for c,(fail,n,risk) in pooled.items():
        print("Selected calibration",c,fail,n,fail/n,risk/n)
    with (root/"full/qc-frames.csv").open() as f:
        q=[r for r in csv.DictReader(f) if r["condition"]=="clean"]
    assert len(q)==4345 and sum(int(r["bad"]) for r in q)==1316
    for score,expected in (("motion",692),("err",694),("midpoint",310)):
        ordered=sorted(q,key=lambda r:(-float(r[score]),r["case"],int(r["frame"])))
        caught=sum(int(r["bad"]) for r in ordered[:869])
        assert caught==expected
        print("Ranking at 869 inspections",score,caught,len({r["case"] for r in ordered[:869]}))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path,nargs="?",default=Path(__file__).resolve().parents[1])
    main(p.parse_args().root)
