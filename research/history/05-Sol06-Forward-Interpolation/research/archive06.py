"""Independent archive evidence and exact SOL03 matching-panel recovery."""
from collections import Counter,defaultdict
import csv,gzip,json
from pathlib import Path
from io_data import ROOT,dump,mini

def records(path):
    with gzip.open(path,"rt") as f:
        yield from map(json.loads,f)

def history(ds):
    root=ROOT.parent/"EgoFlow-Keyframe-Study-20261213T0246+0700"/"results"
    items=[]
    for path in sorted(root.glob("edges-*.jsonl.gz")):
        for row in records(path):
            if row["category"]!="vehicle.car" or row["motion"]!="moving" or len(row["frames"])<17:
                continue
            l=row["frames"][0]
            want=(4,8,12,16,20)
            edges={r["b"]-l:r for r in row["edges"] if r["a"]==l and r["b"]-l in want}
            items.append(dict(scene=row["scene"],log=row["log"],track=row["track"],handle=row["handle"],
                              left=l,span=len(row["frames"]),condition=row["condition"],edges=edges))
    return items

def audit():
    ds=mini()
    panel=history(ds)
    out=ROOT/"results"
    dump(out/"historical-panel.json",panel)
    counts=defaultdict(Counter)
    for r in panel:
        for g,e in r["edges"].items():
            c=counts[r["condition"],g]
            c.update(n=1,whole=int(e["strict"]))
            c[e["method"]]+=1
            c["fallback:"+str(e["fallback"])]+=1
    report=[dict(condition=c,gap=g,**v) for (c,g),v in sorted(counts.items())]
    assert [counts["clean",g]["whole"] for g in (4,8,12,16)]==[116,80,56,37],counts
    assert [counts["noise",g]["whole"] for g in (4,8,12,16)]==[17,6,7,1]
    s02=ROOT.parent/"EgoFlow-LiDAR-Research-20261213T0145+0700"/"results"
    with (s02/"by-horizon.tsv").open() as f:
        totals=defaultdict(Counter)
        for r in csv.DictReader(f,delimiter="\t"):
            if r["scope"]=="mini" and r["condition"]=="GT" and r["task"]=="forward" and r["arm"] in ("A-bounded","B-adaptive-cv","B-adaptive-ctrv"):
                for k in ("targets","predictions","pred_when_outside"):
                    totals[r["arm"]][k]+=int(r[k])
    raw=defaultdict(Counter)
    for r in csv.DictReader(gzip.open(s02/"paired-frames.csv.gz","rt")):
        if r["scope"]=="mini" and r["task"]=="forward" and "ctrv" in r.get("variant",""):
            k=(r["variant"],r["baseline"],r["condition"])
            raw[k].update(n=1,delta=float(r["delta"]))
    s05=ROOT.parent/"EgoFlow-Adaptive-Viterbi-20261213T041035+0700"/"results/full/summary.json"
    anchors=[r for r in json.loads(s05.read_text()) if r["scope"]=="all" and r["condition"] in ("clean","stress_noise") and r["method"] in ("B0","B4-smooth")]
    dump(out/"archive-checks.json",dict(S03=report,S02=totals,S02_paired=[dict(arms=k,**v) for k,v in raw.items()],S05=anchors))
    print("SOL03 exact panel",len(panel)//2,report[:4])
    print("SOL02 rows",dict(totals))

if __name__=="__main__":
    audit()
