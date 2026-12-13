"""Single-process latency replay of the same frame read with and without LiDAR tracking."""
from __future__ import annotations
import argparse
import json
import resource
from pathlib import Path
from statistics import median

import numpy as np

from candidate import tracking
from common import ROOT, MANUAL, clock, dump, global_scan, load, make_anchor, raw_scan, restore_frames
from n1_02b.config import load_config
from n1_02b.service import StudioService
from n1_02b.store import StudioStore

def run(out, repeats):
    matrix=load(out/"manifest.json")
    case=next(c for c in matrix["cases"] if c["scene"]==MANUAL and c["condition"]=="bus-one")
    frames=restore_frames(matrix["frames"][MANUAL])
    anchor=make_anchor(frames[0],case["anchors"][0],case["track"])
    base=Path(matrix["roots"][MANUAL])
    db=out/"db/A-bus-one-track.sqlite3"
    svc=StudioService(StudioStore(db),load_config(db_path=db))
    rows=[]
    for cache in ("empty_python_cache","warm_python_cache"):
        for rep in range(repeats):
            for kind in ("A","B") if rep%2==0 else ("B","A"):
                if cache=="empty_python_cache":
                    raw_scan.cache_clear()
                    global_scan.cache_clear()
                else:
                    tracking([anchor],frames,base,case["targets"])
                cpu_start=resource.getrusage(resource.RUSAGE_SELF)
                start=clock()
                response=svc.get_frame(MANUAL,10,stride=1)
                display=clock()-start
                box=response["previews"][0]
                assert box["track_id"]==case["track"] and response["visible_box_count"]==0
                steps=tracking([anchor],frames,base,case["targets"]) if kind=="B" else {}
                direct_ms=clock()-start
                elapsed=resource.getrusage(resource.RUSAGE_SELF)
                rows.append(dict(mode=kind,cache=cache,rep=rep,display_ms=display,direct_ms=direct_ms,
                                 read_ms=sum(x["read_ms"] for x in steps.values()),
                                 algo_ms=sum(x["algo_ms"] for x in steps.values()),
                                 cpu_ms=1e3*(elapsed.ru_utime+elapsed.ru_stime-cpu_start.ru_utime-cpu_start.ru_stime),
                                 rss_bytes=elapsed.ru_maxrss,
                                 steps_ms=[x["read_ms"]+x["algo_ms"] for x in steps.values()]))
    svc.close()
    dump(out/"jump-repeats.json",rows)
    stats={}
    for cache in ("empty_python_cache","warm_python_cache"):
        for mode in ("A","B"):
            sample=[d for d in rows if d["mode"]==mode and d["cache"]==cache]
            values={k:dict(p50=median(d[k] for d in sample),p95=float(np.quantile([d[k] for d in sample],.95)))
                    for k in ("direct_ms","display_ms","read_ms","algo_ms","cpu_ms","rss_bytes")}
            values["step_intermediate_ms"]=dict(p50=float(np.median([x for d in sample for x in d["steps_ms"]])),
                p95=float(np.quantile([x for d in sample for x in d["steps_ms"]],.95))) if mode=="B" else None
            stats[f"{cache}/{mode}"]=values
    dump(out/"jump-timing.json",stats)
    print(json.dumps(stats,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--repeats",type=int,default=15)
    a=p.parse_args()
    run(a.out,a.repeats)
