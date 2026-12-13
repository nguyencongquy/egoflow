"""Seal F16 restart forecasts and compare geometry on common emitted clocks."""
from collections import defaultdict,Counter
import gzip,json,math
from pathlib import Path
import numpy as np
from archive06 import records
from archive07 import cohorts,S06
from io_data import ROOT,dump,mini,load
from motion06 import forecasts
from evaluate07 import grade
from run07 import encode
from sensors07 import SweepIndex

def summarize(rows):
    out={}
    for (track,mode),by in rows.items():
        result={}
        for h in (1,4,8,16):
            x=[rr for rr in by.values() if h in rr and all(i in rr and rr[i]["ref"] is not None for i in range(1,h+1))]
            result[str(h)]={"n":len(x),"prefix":sum(all(rr[i]["ok"] for i in range(1,h+1)) for rr in x),
                            "pointwise":sum(rr[h]["ok"] for rr in x),"emitted":sum(rr[h]["box"] is not None for rr in x)}
        result["origins"]=len(by)
        result["post_emit"]=sum(v["post"] and v["box"] is not None for rr in by.values() for v in rr.values())
        out[track+"/"+mode]=result
    return out

def main():
    ds=mini(); jobs,hist,_,_=cohorts(ds)
    data=load(ROOT/"results/sensor-warm-scores.json") if (ROOT/"results/sensor-warm-scores.json").exists() else []
    rows=defaultdict(lambda:defaultdict(dict))
    for v in data:
        rows[v["tracker"],v["method"]][v["id"]][v["offset"]]=v
    restart=[p for p in jobs.values() if p["panel"]=="restart" and p["condition"]=="clean"]
    timeline=SweepIndex()
    availability={}
    for r in hist.values():
        f=ds[r["scene"]]["frames"][r["a"]]
        current=timeline.packet[timeline.keys[f["sample"]]]
        count=0
        while current["prev"] and count<10:
            current=timeline.packet[current["prev"]]
            if current["ts"]<f["ts"]-500000:
                break
            count+=int((timeline.root/current["path"]).is_file())
        availability[r["id"]]=count
    cache={r["id"]:r["modes"]["P"] for r in records(S06/"results/full/predictions.jsonl.gz") if r["id"] in {p["id"] for p in restart}}
    output=ROOT/"results"
    with gzip.open(output/"restart-predictions.jsonl.gz","wt") as fd:
        for p in restart:
            sc=ds[p["scene"]]
            f=sc["frames"]
            hist_confirmed=[(int(i),f[int(i)]["ts"],b) for i,b in sorted(p["anchors"].items(),key=lambda a:int(a[0]))]
            steps=[(i,f[i]["ts"]) for i in range(p["a"]+1,p["b"]+1)]
            dd=forecasts(hist_confirmed,steps)
            for arm,samples in dd.items():
                native=[dict(f=i,box=v,reason=r,read_until=None) for i,(v,r) in samples.items()]
                assert json.loads(json.dumps(native,default=encode))==cache[p["id"]][arm]
            fd.write(json.dumps(dict(id=p["id"],predictions=dd),default=encode,separators=(",",":"))+"\n")
    index={p["id"]:p for p in restart}
    for q in records(output/"restart-predictions.jsonl.gz"):
        p=index[q["id"]]; t=ds[p["scene"]]["truth"][p["track"]]
        for mode,arm in q["predictions"].items():
            for f,(b,why) in arm.items():
                f=int(f); ref=t[f][0] if f in t else None
                rows["confirmed_F16",mode][q["id"]][f-p["a"]]=dict(ref=ref,box=b,post=f>max(t),**grade(b,ref))
    dump(output/"forecast-summary.json",dict(stats=summarize(rows),preorigin_audit=dict(histogram=Counter(availability.values()),
        arms="No past-only sweep estimator selected. Sensor-warm uses only tracked keyframes through +4.")))

if __name__=="__main__":
    main()
