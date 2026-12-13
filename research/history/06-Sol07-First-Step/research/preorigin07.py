"""Past-only F0 history diagnostic. Timestamp gates apply before reading any scan."""
from collections import Counter, defaultdict
import gzip,json
from archive07 import cohorts
from evaluate07 import grade
from forecast07 import summarize
from io_data import ROOT,dump,load,mini
from motion06 import StepTracker,forecasts
from run07 import encode
from sensors07 import SweepIndex,lidar,origin,read_scan

def estimate(timeline,scene,frame,box):
    current=timeline.packet[timeline.keys[frame["sample"]]]
    ts=frame["ts"]
    state=StepTracker([(frame["idx"],ts,box)],lidar(scene,frame),-1)
    attempts=[]
    last=ts
    seed=None
    while current["prev"]:
        current=timeline.packet[current["prev"]]
        if ts-current["ts"]>500_000:
            break
        if last-current["ts"]<180_000:
            continue
        assert current["ts"]<last<=ts
        cloud=read_scan(timeline.root,current)
        _,_,diag=state.step(current["ts"],cloud,origin(current) if cloud is not None else None)
        attempts.append(dict(ts=current["ts"],path=current["path"],**diag))
        last=current["ts"]
        if state.time==last:
            seed=state.current
    return (state.time,seed),attempts

def main():
    ds=mini()
    _,hist,_,_=cohorts(ds)
    timeline=SweepIndex()
    out=ROOT/"results"
    jobs={r["id"]:r for r in load(out/"roll-requests.json")}
    with gzip.open(out/"preorigin-predictions.jsonl.gz","wt") as fd:
        for k,r in jobs.items():
            scene=ds[r["scene"]]
            frames=scene["frames"]
            a=r["a"]; f=frames[a]; box=r["anchors"][str(a)]
            prior,attempts=estimate(timeline,scene,f,box)
            known=[(a,f["ts"],box)]
            if prior[1] is not None:
                known.insert(0,(a-1,*prior))
            assert all(clock<f["ts"] for _,clock,_ in known[:-1])
            schedule=[(i,frames[i]["ts"]) for i in range(a+1,r["b"]+1)]
            sealed=forecasts(known,schedule)
            fd.write(json.dumps(dict(id=k,eligible=len(known)>1,cutoff=f["ts"],
                attempts=attempts,history=known,forecast=sealed), default=encode, allow_nan=False)+"\n")
    rows=defaultdict(lambda:defaultdict(dict))
    attempts=Counter()
    from archive06 import records
    for v in records(out/"preorigin-predictions.jsonl.gz"):
        k=v["id"];r=jobs[k]
        if k not in hist: continue
        attempts.update(historical_attempts=len(v["attempts"]),origins_with_attempts=bool(v["attempts"]),
                        origins_trusted=v["eligible"])
        for mode in ("hold","CV","Damped"):
            for i,(b,_) in v["forecast"][mode].items():
                i=int(i)
                truth=ds[r["scene"]]["truth"][r["track"]]
                ref=truth[i][0] if i in truth else None
                value=dict(box=b,ref=ref,post=i>max(truth),**grade(b,ref))
                rows["historical_all",mode][k][i-r["a"]]=value
                if v["eligible"]:
                    rows["matched_trusted",mode][k][i-r["a"]]=value
    dump(out/"preorigin-summary.json",dict(origins=attempts,stats=summarize(rows),min_spacing_us=180000,max_lookback_us=500000))
if __name__=="__main__":
    main()
