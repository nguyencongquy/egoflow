"""Phase A. Exhaustive production Auto edge measurements and independent DP oracle."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import math
from pathlib import Path
from time import perf_counter

from geometry import is_vehicle, measure, predict
from io_data import ROOT, dump, mini, noise, runs

def shortest_path(frames, edges, score="strict"):
    cost={frames[0]:(1,[frames[0]])}
    for j in frames[1:]:
        feasible=[(cost[i][0]+1,cost[i][1]+[j]) for i in frames if i<j and
                  (j==i+1 or edges[i,j][score])]
        cost[j]=min(feasible,key=lambda item:(item[0],list(reversed(item[1]))))
    return cost[frames[-1]][1]

def scene_matrix(item):
    name,scene,out=item
    ts=[f["ts"] for f in scene["frames"]]
    count=0
    t0=perf_counter()
    with gzip.open(out/f"edges-{name}.jsonl.gz","wt",compresslevel=4) as file:
        for index,(tid,track) in enumerate(sorted(scene["truth"].items())):
            category=track[min(track)][1]
            if not is_vehicle(category):
                continue
            handle=f"obj-{index:03}"
            first=track[min(track)][0][0]
            motion="stationary" if max(math.dist(item[0][0],first) for item in track.values())<=.5 else "moving"
            for frames in runs(track):
                if len(frames)<2:
                    continue
                for condition in ("clean","noise"):
                    anchors={i:track[i][0] if condition=="clean" else noise(track[i][0],name+handle,i) for i in frames}
                    edges={}
                    for p,l in enumerate(frames[:-1]):
                        for r in frames[p+1:]:
                            preds,diag=predict(scene,handle,category,l,r,anchors[l],anchors[r])
                            values=[measure(b,track[b.frame_index][0],category) for b in preds]
                            expected=r-l-1
                            assert len(values)==expected
                            k=sum(row["strict"] for row in values)
                            q=sum(row["hq"] for row in values)
                            row=dict(a=l,b=r,seconds=(ts[r]-ts[l])/1e6,n=expected,ok=k,ok95=q,
                                strict=bool(expected and k==expected),hq=bool(expected and q==expected),
                                min_iou=min((v["iou"] for v in values),default=None), iou_sum=sum(v["iou"] for v in values),
                                method=diag.get("method_used"),fallback=diag.get("fallback_reason"),
                                strict_bits="".join("1" if v["strict"] else "0" for v in values))
                            edges[l,r]=row
                            count+=1
                    def longest(keys, field):
                        return max((edges[key] for key in keys if edges[key][field]),key=lambda x:(x["b"]-x["a"],x["seconds"]),default=None)
                    def nonmonotone():
                        return sum(any(edges[l,r]["strict"] and any(not edges[l,k]["strict"] for k in frames if l+1<k<r)
                                       for r in frames if r>l+2) for l in frames[:-2])
                    file.write(json.dumps(dict(scene=name,log=scene["log"],track=tid,handle=handle,condition=condition,
                       category=category,motion=motion,frames=frames,edges=list(edges.values()),
                       from_start=longest(((frames[0],j) for j in frames[1:]),"strict"),
                       anywhere=longest(edges,"strict"),from_start95=longest(((frames[0],j) for j in frames[1:]),"hq"),
                       oracle=shortest_path(frames,edges),oracle95=shortest_path(frames,edges,"hq"),
                       nonmonotone_starts=nonmonotone()),separators=(",",":"))+"\n")
    return name,count,round(perf_counter()-t0,2)

def manifest(ds):
    return {name:dict(log=s["log"],frames=len(s["frames"]),track_count=len(s["truth"]),
                    box_count=sum(map(len,s["truth"].values())),missing_scan=sum(not (Path(s["root"])/f["path"]).is_file() for f in s["frames"]),
                    scene_token=s["token"]) for name,s in ds.items()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--small",action="store_true")
    p.add_argument("--workers",type=int,choices=(1,2,3,4),default=4)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    ds=mini({"scene-0655","scene-0916"} if args.small else None)
    dump(args.out/"inventory.json",manifest(ds))
    from multiprocessing import get_context
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=get_context("fork")) as ex:
        for row in ex.map(scene_matrix,[(n,s,args.out) for n,s in ds.items()]):
            print(*row,flush=True)

if __name__=="__main__":
    main()
