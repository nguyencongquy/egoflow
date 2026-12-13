"""Audit B2 reverse consistency and retrospective stress strata, plus identity proxy for all outputs."""
from collections import Counter,defaultdict
import csv
import math
from n1_02b.contract import yaw_from_quat
from io_data import ROOT, dump, mini
from lattice05 import Hyp
from run05 import read
from run_adaptive04 import score
from viterbi05 import legacy_decode, old

def labels(row,truth,near,scene):
    ts=[f["ts"] for f in scene["frames"]]
    start,end=row["a"],row["b"]
    frames=list(range(start,end+1))
    ref=[truth[i][0] for i in frames]
    speed=[math.dist(a[0],b[0])*1e6/(ts[i+1]-ts[i]) for a,b,i in zip(ref,ref[1:],frames)]
    yaw=[yaw_from_quat(q) for _,_,q in ref]
    tags=[]
    if max(math.dist(ref[0][0],b[0]) for b in ref)<=.50: tags.append("static_reference")
    if max(speed)-min(speed)>=2: tags.append("speed_change")
    if max(abs(old.wrap(u-yaw[0])) for u in yaw)>=math.radians(20): tags.append("turn")
    if min(truth[i][3] for i in frames[1:-1])<=5: tags.append("sparse")
    if any(truth[i][2]=="1" for i in frames[1:-1]): tags.append("severe_occlusion")
    if any(math.dist(truth[i][0][0],o[0])<5 for i in frames[1:-1] for tid,o in near[i] if tid!=row["track"]): tags.append("near_vehicle")
    return tags

def main():
    out=ROOT/"results/full"
    ds=mini()
    near={}
    for name,sc in ds.items():
        index=defaultdict(list)
        for tid,track in sc["truth"].items():
            if track[min(track)][1].startswith("vehicle."):
                for f,v in track.items():
                    index[f].append((tid,v[0]))
        near[name]=index
    reverse=Counter()
    tags={}
    for row in read(out/"predictions.jsonl.gz"):
        if row["condition"].startswith("stress"):
            s=ds[row["scene"]]
            labels0=labels(row,s["truth"][row["track"]],near[row["scene"]],s)
            tags[row["condition"],row["case"]]=[f'gap_{row["b"]-row["a"]}',*labels0]
        if row["reason"]=="eligible":
            l=[[Hyp(**{k:h[k] for k in Hyp.__dataclass_fields__}) for h in layer] for layer in row["lattice"]["improved"]]
            time=row["time"]
            forward=tuple(row["decisions"]["B2"]["path"])
            backwards=legacy_decode(l[::-1],time[::-1])
            reverse["tested"]+=1
            reverse["path_mismatch"]+=forward!=backwards[0][1][::-1]
            reverse["cost_mismatch"]+=abs(row["decisions"]["B2"]["best"]-backwards[0][0])>1e-8
    groups=defaultdict(Counter)
    with (out/"scores-segments.csv").open() as f:
        for r in csv.DictReader(f):
            for key in tags.get((r["condition"],r["case"]),()):
                d=groups[r["condition"],key,r["method"]]
                d.update(segments=1,targets=int(r["targets"]),strict=int(r["ok"]),whole=int(r["whole"]),
                         broken=int(r["broken_A"]),proposal=int(r["proposed"]))
    dump(out/"stress-strata.json",[dict(condition=c,tag=s,method=m,**v) for (c,s,m),v in sorted(groups.items())])
    warnings=defaultdict(Counter)
    overlap_cache={}
    from itertools import groupby
    detail=[]
    for r in read(out/"scores-frames.jsonl.gz"):
        if r["iou"]>=.70:
            continue
        warnings[r["condition"],r["method"]]["low_iou"]+=1
        c=r["box"][0]
        k=(r["scene"],r["track"],r["frame"],str(r["box"]))
        if k not in overlap_cache:
            overlaps=[score(r["box"],b,"vehicle.car")["iou"] for tid,b in near[r["scene"]][r["frame"]]
                      if tid!=r["track"] and math.dist(c,b[0])<5]
            overlap_cache[k]=max(overlaps,default=0.)
        value=overlap_cache[k]
        if value>.25 and value>r["iou"]:
            warnings[r["condition"],r["method"]]["warning"]+=1
            warnings[r["condition"],r["method"]]["on_proposals"]+=r["proposed"]
            if r["case"].startswith("case-"):
                detail.append(dict(case=r["case"],method=r["method"],frame=r["frame"],iou=r["iou"],overlap=value))
    dump(out/"identity-proxy-all.json",{"groups":[dict(condition=c,method=m,**r) for (c,m),r in sorted(warnings.items())],
         "named":detail,"definition":"other box overlap >0.25 and above target overlap, evaluated only when target IoU <0.70"})
    dump(out/"B2-reversal-check.json",{k:int(v) for k,v in reverse.items()})
if __name__=="__main__":
    main()
