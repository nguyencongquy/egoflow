"""Score sealed SOL08 predictions with the copied independent scorer."""
from collections import defaultdict,Counter
import argparse,gzip,math,json,hashlib
from pathlib import Path
import numpy as np
from archive06 import records
from archive07 import cohorts
from common08 import S07,independent
from io_data import ROOT,dump,load,mini

HORIZONS=(1,4,8,16)
REFS={"pairs":("B1","hold","T20"),"roll":("B1","hold","T20-time","guard"),"intervals":("auto","B0-multi","Bilateral")}
DIAG="53cf9c55dd8644bea67b9f009fc1ee38"

def rating(box,ref):
    v=independent(box,ref)
    if v is None:
        return dict(ok=False,iou=0.,xy=None,xyz=None,yaw=None,bottom=None)
    bottom=box[0][2]-box[1][2]/2-ref[0][2]+ref[1][2]/2
    return dict(ok=v.pass_c10_strict,iou=v.iou_3d,xy=v.xy_err_m,xyz=v.xyz_err_m,yaw=v.yaw_err_deg,bottom=bottom)

def suspects(s,idx,track,b,fit,index):
    if b is None or fit["xy"] is None or fit["iou"]>=.70: return None
    best=fit["iou"]
    choice=None
    for other,ref in index[idx]:
        if other==track or math.dist(b[0],ref[0])>=5: continue
        v=independent(b,ref).iou_3d
        if v>best and v>.25:
            best=v
            choice=other
    return choice

def episodes(vals,kind):
    if kind=="intervals":
        expected=len(vals)
        yield expected+1,vals
    else:
        for k in HORIZONS if kind!="pairs" else (1,):
            items=[r for r in vals if r["offset"]<=k]
            if len(items)==k and all(r["ref"] is not None for r in items):
                yield k,items

def ep(q,group,h,arm,rows,start_reference=None):
    bad=[r for r in rows if not r["ok"]]
    previous=None
    count=0; last=None
    for r in rows:
        t=r["rival"]
        count+=bool(t and (t!=previous or r["frame"]!=last+1))
        last=r["frame"];previous=t
    return dict(id=q["id"],scene=q["scene"],log=q["log"],track=q["track"],group=group,h=h,arm=arm,
        ok=not bad,pointwise=rows[-1]["ok"],updates=sum(r["accepted"] for r in rows),
        correct_updates=sum(r["accepted"] and r["ok"] for r in rows),rival_frames=sum(r["rival"] is not None for r in rows),
        rival_events=count,emitted=sum(r["box"] is not None for r in rows),required=len(rows),corrections=len(bad),
        first_bad=bad[0]["frame"] if bad else None,first_bad_s=bad[0]["seconds"] if bad else None,
        min_iou=min(r["iou"] for r in rows),recovered=bool(bad and any(r["ok"] for r in rows if r["frame"]>bad[0]["frame"])))

def groups_for(kind,q,d,obs,hist_keys):
    t=d["truth"][q["track"]];a=q["a"];b=q["b"]
    if kind=="pairs":
        step=math.dist(q["box"][0][:2],t[b][0][0][:2])
        n=t[b][3]
        bins="0" if n==0 else "1–4" if n<5 else "5–11" if n<12 else "12–24" if n<25 else "25+"
        out=["all","points_"+bins]
        if q["id"] in obs:
            out+=["observable"]
            if step>=2: out+=["observable2m"]
        if step<.10: out.append("near_static")
        if q["log"] in d["dev_logs"]: out.append("development")
        else: out.append("locked")
        return out
    if kind=="roll":
        if q["panel"]=="f0_supported": return ["f0_supported"]
        return ["historical50" if (q["scene"],q["track"],a) in hist_keys else "cold_controls"]
    out=[q["panel"]+"_"+q["condition"]]
    if q["panel"]=="I-history" and (q["scene"],q["track"],a) in hist_keys:
        out.append("I-moving50_"+q["condition"])
    if q["panel"]=="I-named": out.append(q["tag"])
    return out

def normalized(r):
    return dict(frame=r["frame"],box=r.get("geometry"),diag=dict(state=r.get("state"),reason=r.get("reason"),support=r.get("support")),
                trusted=r.get("state") in ("observed","reacquired"))

def summarize(episodes,refs):
    by=defaultdict(lambda:defaultdict(dict))
    for it in episodes:
        by[it["group"],it["h"]][it["arm"]][it["id"]]=it
    out=[]
    for (group,h),all_arms in by.items():
        for view in ("all","exclude0103"):
            arms={k:{j:r for j,r in data.items() if view=="all" or r["log"]!=DIAG} for k,data in all_arms.items()}
            for arm,data in arms.items():
                rr=list(data.values())
                if not rr: continue
                bytrack=defaultdict(list)
                for t in rr: bytrack[t["track"]].append(t["ok"])
                totals={k:sum(r[k] for r in rr) for k in ("ok","pointwise","updates","correct_updates","rival_frames","rival_events",
                                                         "emitted","required","corrections","recovered")}
                failures=[t["first_bad_s"] for t in rr if t["first_bad_s"] is not None]
                row=dict(group=group,h=h,view=view,arm=arm,n=len(rr),tracks=len(bytrack),track_average=float(
                    np.mean([np.mean(v) for v in bytrack.values()])),first_failure_median_s=float(np.median(failures)) if failures else None,
                    **totals)
                row["comparisons"]={}
                for ref in refs:
                    if ref==arm or ref not in arms: continue
                    other=arms[ref]; keys=data.keys()&other.keys()
                    if not keys: continue
                    lg=defaultdict(lambda:[0,0]);gain=loss=0; badtracks=set()
                    for k in sorted(keys):
                        t=data[k]; old=other[k]
                        change=int(t["ok"])-int(old["ok"])
                        gain+=change==1
                        loss+=change==-1
                        if change==-1: badtracks.add(t["track"])
                        lg[t["log"]][0]+=change;lg[t["log"]][1]+=1
                    rng=np.random.default_rng(20261213)
                    l=np.array(list(lg.values()))
                    b=l[rng.integers(len(l),size=(2000,len(l)))].sum(axis=1)
                    row["comparisons"][ref]=dict(n=len(keys),gained=gain,lost=loss,tracks_lost=len(badtracks),
                        ref_ok=sum(other[k]["ok"] for k in keys),logs=dict(lg),
                        ci_pct=(np.quantile(b[:,0]/b[:,1],[.025,.975])*100).tolist())
                out.append(row)
    return out

def grade_section(kind,out):
    ds=mini(); _,hist,obs,_=cohorts(ds)
    opt={x["id"] for x in obs}
    hk={(q["scene"],q["track"],q["a"]) for q in hist.values()}
    development=sorted({s["log"] for s in ds.values()})[:2]
    rivals={}
    for name,s in ds.items():
        s["dev_logs"]=development
        vals=defaultdict(list)
        for track,frames in s["truth"].items():
            for i,part in frames.items():
                if part[1].startswith("vehicle."): vals[i].append((track,part[0]))
        rivals[name]=vals
    req={q["id"]:q for q in load(out/f"{kind}-requests.json")}
    old=defaultdict(lambda:defaultdict(list))
    if kind in ("pairs","roll"):
        for r in records(S07/f"results/{kind}-scores.jsonl.gz"):
            if r["id"] in req and r["arm"] in ("T2","B1","T20","T20-time","hold","heading"):
                if kind=="roll" and r["arm"] in ("hold","B1"):
                    continue
                old[r["id"]][r["arm"]].append(normalized(r))
    ep_all=[];p_ep=[]
    errors=defaultdict(list); coverage=defaultdict(Counter);time=defaultdict(list)
    with gzip.open(out/f"{kind}-scores.jsonl.gz","wt",compresslevel=4) as fd:
        for n,p in enumerate(records(out/f"{kind}-predictions.jsonl.gz")):
            q=req[p["id"]];name=q["scene"];s=ds[name];t=s["truth"][q["track"]];a=q["a"]
            groups=groups_for(kind,q,s,opt,hk)
            if kind=="intervals":
                assert p["endpoints"]==[q["anchors"][str(i)] for i in (a,q["b"])]
                sources=p["modes"]
                time["Center-Bilateral"].append((p["ms"],0))
            elif kind=="roll":
                sources={m:v["rows"] for m,v in p["modes"].items()}|old[p["id"]]
                for m,v in p["modes"].items():
                    if "ms" in v: time[m].append((v["ms"],v["reads"]))
            else:
                sources={m:[v] for m,v in p["modes"].items()}|old[p["id"]]
                time["rank_with_trace"].append((p["ms"],2))
            def score_stream(rows,arm,origin,group):
                vals=[]
                for r in rows:
                    i=r.get("frame",r.get("f")); b=r["box"]; ref=t[i][0] if i in t else None
                    assert i>origin and (kind!="intervals" or i<q["b"])
                    score=rating(b,ref)
                    d=r.get("diag",{})
                    row=dict(id=q["id"],arm=arm,groups=group,frame=i,offset=i-origin,
                        seconds=(s["frames"][i]["ts"]-s["frames"][origin]["ts"])/1e6,
                        accepted=bool(r.get("trusted")) or r.get("state")=="agreement",state=d.get("state",r.get("state")),
                        reason=d.get("reason"),box=b,ref=ref,post=i>max(t),scene=name,track=q["track"],log=q["log"],**score)
                    row["rival"]=suspects(s,i,q["track"],b,score,rivals[name]) if not arm.startswith("P/") else None
                    vals.append(row)
                    fd.write(json.dumps(row,allow_nan=False,separators=(",",":"))+"\n")
                    for g in group:
                        c=coverage[g,arm,i-origin]
                        c.update(clock=1,emitted=b is not None,required=ref is not None,post=row["post"] and b is not None,
                                 strict=score["ok"],rival=row["rival"] is not None)
                        if ref is not None and b is not None and g in ("observable","near_static","historical50","f0_supported","I-history_clean","I-history_noise","I-moving50_clean","I-moving50_noise"):
                            errors[g,arm,(q["b"]-a if kind=="intervals" else i-origin)].append(
                                [score[k] for k in ("xy","xyz","yaw","bottom","iou")])
                return vals
            for arm,rows in sources.items():
                vals=score_stream(rows,arm,a,groups)
                for h,v in episodes(vals,kind):
                    for g in groups:
                        ep_all.append(ep(q,g,h,arm,v))
            if kind=="roll":
                for tracker,methods in p["warm"].items():
                    if not methods: continue
                    origin=a+4
                    for method in ("hold","CV","Damped"):
                        arm="P/"+method
                        selected=[dict(frame=int(i),box=x[0]) for i,x in methods[method].items()]
                        group=[g+"_warm_"+tracker for g in groups]
                        vals=score_stream(selected,arm,origin,group)
                        for h,v in episodes(vals,"roll"):
                            for g in group:
                                p_ep.append(ep(q,g,h,arm,v))
            if n%1000==0: print(kind,n,len(req),flush=True)
    combined=ep_all+p_ep
    with gzip.open(out/f"{kind}-episodes.jsonl.gz","wt") as fd:
        for e in combined: fd.write(json.dumps(e,separators=(",",":"))+"\n")
    dump(out/f"{kind}-summary.json",summarize(ep_all,REFS[kind])+summarize(p_ep,("P/hold","P/CV")))
    def stats(v):
        arr=np.asarray(v)
        result={k:np.quantile(arr[:,j],[.5,.95]).tolist() for j,k in enumerate(("xy","xyz","yaw","signed_bottom","iou"))}
        return result|dict(n=len(arr),abs_bottom=np.quantile(abs(arr[:,3]),[.5,.95]).tolist(),
                           floating=int((arr[:,3]>.15).sum()),sinking=int((arr[:,3]<-.15).sum()),min_iou=float(arr[:,4].min()))
    dump(out/f"{kind}-errors.json",[dict(group=g,arm=a,h=h,**stats(v)) for (g,a,h),v in errors.items()])
    dump(out/f"{kind}-coverage.json",[dict(group=g,arm=a,h=h,**v) for (g,a,h),v in coverage.items()])
    dump(out/f"{kind}-timing.json",{m:dict(n=len(v),ms=np.quantile(np.asarray(v)[:,0],[.5,.95]).tolist(),
         reads=np.quantile(np.asarray(v)[:,1],[.5,.95]).tolist()) for m,v in time.items()})
    print("scored",kind,len(ep_all),len(p_ep),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("kind",choices=("pairs","roll","intervals"))
    parser.add_argument("--out",type=Path,default=ROOT/"results")
    args=parser.parse_args()
    grade_section(args.kind,args.out)
