"""Reproduce SOL06 forecast on three genuinely available reference-seeded anchors."""
from collections import defaultdict
import gzip,json
from archive06 import records
from archive07 import S06
from evaluate07 import grade
from forecast07 import summarize
from io_data import ROOT,dump,load,mini
from motion06 import forecasts
from run07 import encode

def main():
    ds=mini()
    requests={r["id"]:r for r in load(S06/"results/full/requests.json") if r["panel"]=="warm"}
    rows=defaultdict(lambda:defaultdict(dict))
    base=ROOT/"results"
    with gzip.open(base/"confirmed-warm-predictions.jsonl.gz","wt") as fd:
        for original in records(S06/"results/full/predictions.jsonl.gz"):
            k=original["id"]
            if k not in requests: continue
            r=requests[k]
            scene=ds[r["scene"]]
            frames=scene["frames"]
            a=r["a"]
            keys=sorted(int(i) for i in r["anchors"])
            assert keys[-1]==a
            observed=[(i,frames[i]["ts"],r["anchors"][str(i)]) for i in keys]
            schedule=[(i,frames[i]["ts"]) for i in range(a+1,r["b"]+1)]
            sealed=forecasts(observed,schedule)
            fd.write(json.dumps(dict(id=k,cutoff=frames[a]["ts"],prediction=sealed),
                default=encode,allow_nan=False)+"\n")
    for item in records(base/"confirmed-warm-predictions.jsonl.gz"):
        k=item["id"]
        r=requests[k]
        truth=ds[r["scene"]]["truth"][r["track"]]
        for method,arm in item["prediction"].items():
            for idx,(b,_) in arm.items():
                i=int(idx)
                ref=truth[i][0] if i in truth else None
                rows[r["condition"],method][k][i-r["a"]]=dict(box=b,ref=ref,post=i>max(truth),**grade(b,ref))
    dump(base/"confirmed-warm-summary.json",summarize(rows))
if __name__=="__main__":
    main()
