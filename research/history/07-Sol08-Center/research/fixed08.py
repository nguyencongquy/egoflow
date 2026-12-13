"""Regenerate only fixed-yaw comparator after correcting its mixed-score margin."""
import gzip,json
from archive06 import records
from common08 import single
from io_data import ROOT,mini,load
from run07 import encode
from run08 import short

def main():
    path=ROOT/"results"
    jobs={r["id"]:r for r in load(path/"pairs-requests.json")}
    ds=mini()
    views={k:{a:v[a] for a in ("frames","root")} for k,v in ds.items()}
    with gzip.open(path/"fixed-corrected-predictions.jsonl.gz","wt") as fd:
        for old in records(path/"pairs-predictions.jsonl.gz"):
            if "fixed" not in old["modes"]: continue
            job=jobs[old["id"]]; view=views[job["scene"]]; a=job["a"]
            fixed=short(single(view,view["frames"][a:a+2],job["box"],"fixed",True))
            fd.write(json.dumps(dict(id=job["id"],fixed=fixed),default=encode,allow_nan=False,separators=(",",":"))+"\n")

if __name__=="__main__":
    main()
