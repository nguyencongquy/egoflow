"""Seal unchanged B1 candidate arrays, then evaluate reach and causes."""
from collections import Counter,defaultdict
from dataclasses import asdict
from pathlib import Path
import argparse,gzip,hashlib,json,math
import numpy as np
from scipy.spatial.transform import Rotation
from archive07 import cohorts
from common08 import S07,independent,single,pose_at
from archive06 import records
from io_data import ROOT,dump,load,mini
from n1_02b.contract import yaw_from_quat,quat_mul,quat_from_yaw,wrap_angle_rad
from tracker07 import places
from run07 import encode

def main(smoke=False, reuse=False, output=None):
    ds=mini()
    _,hist,obs,universe=cohorts(ds)
    fr=defaultdict(dict)
    for row in records(S07/"results/pairs-scores.jsonl.gz"):
        fr[row["id"]][row["arm"]]=row
    hist_by={(r["scene"],r["track"],r["a"]):k for k,r in hist.items()}
    historical={r["id"] for r in universe if (r["scene"],r["track"],r["a"]) in hist_by}
    assert len(historical)==50
    obs_ids={r["id"] for r in obs}
    ordered=sorted(universe,key=lambda r:hashlib.sha256(("20261213"+r["id"]).encode()).digest())
    blind={r["id"] for r in ordered[:256]}
    jobs=ordered[:10] if smoke else [r for r in universe if r["id"] in obs_ids|historical|blind]
    out=output or ROOT/("scratch" if smoke else "results")
    out.mkdir(parents=True,exist_ok=True)
    if not reuse:
        seal(ds,jobs,out,blind,historical,smoke)
    summarize(ds,obs,jobs,out,fr,blind,historical,obs_ids,smoke)

def seal(ds,jobs,out,blind,historical,smoke):
    with gzip.open(out/"b1-candidates.jsonl.gz","wt",compresslevel=4) as fd:
        for ix,r in enumerate(jobs):
            a=r["a"];sc=ds[r["scene"]]
            row=single(sc,sc["frames"][a:a+2],r["box"],"baseline",trace=True)
            variants={}
            if r["id"] in blind|historical and not smoke:
                variants["diverse"]=single(sc,sc["frames"][a:a+2],r["box"],"diverse")
            fd.write(json.dumps(dict(id=r["id"],**row,variants=variants),default=encode,allow_nan=False,separators=(",",":"))+"\n")
            if ix%150==0: print(ix,len(jobs),flush=True)
def summarize(ds,obs,jobs,out,fr,blind,historical,obs_ids,smoke):
    index={r["id"]:r for r in jobs}
    calc=defaultdict(Counter)
    rows=[]
    for row in records(out/"b1-candidates.jsonl.gz"):
        rid=row["id"]
        req=index[rid];sc=ds[req["scene"]];a=req["a"];anchor=req["box"]
        old=fr[rid]["B1"];ref=old["ref"]
        assert all(math.dist(a,b)<1e-8 for a,b in zip(row["box"],old["geometry"],strict=True))
        u=row["audit"]
        info=dict(id=rid,log=req["log"],scene=req["scene"],frame=a+1,groups=[g for g,s in (
            ("observable",obs_ids),("historical50",historical),("hash256",blind)) if rid in s],
            hold_equals=all(math.dist(x,y)<1e-9 for x,y in zip(row["box"],anchor)),emitted=row["box"],accepted=row["trusted"] is not None,
            reason=row["diag"].get("reason"),box_strict=old["ok"],box_xy=old["xy"]<=.3,stages={},
            actual_step=math.dist(anchor[0][:2],ref[0][:2]),points0=sc["truth"][req["track"]][a][3],
            points1=sc["truth"][req["track"]][a+1][3])
        def inside(points):
            if not len(points): return 0
            left=Rotation.from_quat(ref[2],scalar_first=True).inv().apply(np.asarray(points)-ref[0])
            return int((abs(left)<=np.asarray(ref[1])[[1,0,2]]/2).all(axis=1).sum())
        info["roi_target"]=inside(u.get("roi_before_sampling",[]))
        info["sample_target"]=inside(u.get("used_roi",[]))
        info["crop"]={k:u.get(k) for k in ("raw","crop_xy","after_height","radius","priors")}
        if "xy" in u:
            p,y=np.asarray(u["xy"]),np.asarray(u["yaw"])
            c,cy=np.asarray(u["coarse"]),np.asarray(u["coarse_yaw"])
            ref_xy=np.asarray(ref[0][:2]); ref_y=yaw_from_quat(ref[2])
            def masks(p,y):
                xy=np.linalg.norm(p-ref_xy,axis=1)<=.30
                yaw=np.abs((y-ref_y+np.pi)%(2*np.pi)-np.pi)<=math.radians(5)
                joint=xy&yaw
                strict=np.zeros(len(p),bool)
                for k in np.flatnonzero(joint):
                    strict[k]=independent(pose_at(anchor,p[k],y[k]),ref).pass_c10_strict
                return np.column_stack((xy,joint,strict))
            scored=masks(p,y)
            post=np.array(u["cost_post"]);pre=np.array(u["cost"]); indexes=np.arange(len(p))
            rank=np.argsort(pre);short=u["shortlist"];winner=u["winner"]
            postrank=sorted(short,key=lambda j:post[j])
            def stage(label,flags,points,angles):
                info["stages"][label]=dict(n=len(points),distinct=int(len(np.unique(np.round(
                    np.column_stack((points,angles)),7),axis=0))),positions=len(np.unique(np.round(points,3),axis=0)),
                    xy=int(flags[:,0].sum()),joint=int(flags[:,1].sum()),strict=int(flags[:,2].sum()))
            cc=masks(c,cy); seeds=u["finalists_coarse"]
            stage("coarse",cc,c,cy)
            stage("seeds",cc[seeds],c[seeds],cy[seeds])
            for name,i in [("all",indexes),("pre1",rank[:1]),("pre5",rank[:5]),("shortlist",short),
                          ("post5",postrank[:5]),("winner",[winner])]:
                stage(name,scored[i],p[i],y[i])
            has=np.flatnonzero(scored[:,2])
            hit=np.flatnonzero(scored[rank,2])
            info.update(winner=winner,pre_winner=int(rank[0]),winner_changed=int(rank[0])!=winner,
                        winner_missing_template=u["template_matches"].get(str(winner),0)<8,
                        has_template=bool(u["template_matches"]),best_strict_rank=int(hit[0]+1) if len(hit) else None,
                        best_strict_gap=float(np.min(pre[has])-pre[rank[0]]) if len(has) else None,
                        winner_support=u["support"][winner],winner_evidence=u["evidence"][winner],
                        coarse_ids=[int(j) for j in seeds],candidate_xy=p[winner].tolist(),
                        duplicate_shortlist=len(short)-info["stages"]["shortlist"]["distinct"])
        for g in info["groups"]:
            c=calc[g]
            c.update(n=1,final=info["box_strict"],emitted_xy=info["box_xy"],held=info["hold_equals"],
                accepted=info["accepted"],strict_hold=info["hold_equals"] and info["box_strict"],
                search=bool(info["stages"]),template_changes=info.get("winner_changed",False),
                template_available=info.get("has_template",False),missing_winner_template=info.get("has_template",False) and info.get("winner_missing_template",False))
            if "diverse" in row["variants"]:
                alt=independent(row["variants"]["diverse"]["box"],ref).pass_c10_strict
                c.update(diverse_n=1,diverse=alt,diverse_gained=alt and not old["ok"],diverse_lost=old["ok"] and not alt)
            if not info["box_strict"]:
                s=info["stages"]
                cause=("crop" if not s else "no_strict_candidate" if not s["all"]["strict"]
                    else "pruned" if not s["shortlist"]["strict"] else "ranking" if not s["winner"]["strict"] else "gate")
                info["first_loss"]=cause
                c[cause]+=1
            for st,val in info["stages"].items():
                for criterion in ("xy","joint","strict"):
                    c[st+"_"+criterion]+=bool(val[criterion])
        rows.append(info)
    dump(out/"stage-ledger.json",rows)
    dump(out/"stage-summary.json",calc)
    if not smoke:
        archived(ds,obs,fr,out)

def archived(ds,obs,fr,out=None):
    totals=defaultdict(Counter)
    reach=Counter()
    for r in obs:
        sc=ds[r["scene"]];a=r["a"]
        f=sc["frames"]
        anchor=r["box"];ref=fr[r["id"]]["B1"]["ref"]; dt=(f[a+1]["ts"]-f[a]["ts"])/1e6
        dx=np.asarray(ref[0][:2])-anchor[0][:2]
        y=yaw_from_quat(anchor[2]); axis=np.array([math.cos(y),math.sin(y)])
        grid=np.array([(x,y) for x in (-1.8,-.9,0,.9,1.8) for y in (-1.8,-.9,0,.9,1.8)])
        centers=np.round(np.concatenate([p[:2]+grid for p in places(anchor,min(dt,.65))]),3)
        fine=np.array([(x,y) for x in (-.3,0,.3) for y in (-.3,0,.3)])
        target=np.array(ref[0][:2])
        reach.update(coarse=int(np.linalg.norm(centers-target,axis=1).min()<=.3),
            all_fine=int(np.linalg.norm(centers[:,None,:]+fine-target,axis=2).min()<=.3),
            lateral=int(abs(dx@np.array([-axis[1],axis[0]]))<=.3),
            rail=int(np.linalg.norm(dx-np.arange(-10,10.01,.2)[:,None]*axis,axis=1).min()<=.3),
            initial_yaw=abs(wrap_angle_rad(yaw_from_quat(ref[2])-y))<=math.radians(5))
        for arm in ("B1","T20"):
            b=fr[r["id"]][arm]["geometry"]
            s=independent(b,ref)
            q=lambda target:quat_mul(quat_from_yaw(wrap_angle_rad(yaw_from_quat(target[2])-yaw_from_quat(b[2]))),b[2])
            scenarios=dict(ref_yaw=(b[0],b[1],q(ref)),old_yaw=(b[0],b[1],q(anchor)),
                z=((b[0][0],b[0][1],ref[0][2]),b[1],b[2]),
                xy=((ref[0][0],ref[0][1],b[0][2]),b[1],b[2]),
                xy_yaw=((ref[0][0],ref[0][1],b[0][2]),b[1],q(ref)))
            totals[arm].update(actual=s.pass_c10_strict,xy_only=s.xy_err_m<=.30,yaw_only=s.yaw_err_deg<=5,
                               step2_strict=int(s.pass_c10_strict and np.linalg.norm(dx)>=2),
                               **{k:independent(val,ref).pass_c10_strict for k,val in scenarios.items()})
    dump((out or ROOT/"results")/"archived-components.json",dict(components={a:{k:int(v) for k,v in c.items()} for a,c in totals.items()},reach={k:int(v) for k,v in reach.items()}))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--reuse",action="store_true")
    parser.add_argument("--archived-only",action="store_true")
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if args.archived_only:
        ds=mini()
        _,_,obs,_=cohorts(ds)
        fr=defaultdict(dict)
        for row in records(S07/"results/pairs-scores.jsonl.gz"):
            fr[row["id"]][row["arm"]]=row
        archived(ds,obs,fr,args.out)
        raise SystemExit(0)
    main(args.smoke,args.reuse,args.out)
