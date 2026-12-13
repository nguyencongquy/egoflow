from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

from common import ROOT, MANUAL, SEED

MAPPING={
    "B-track":"A-hold","B-no-template":"A-hold","B-track-xy":"A-hold","B-track-no-z":"A-hold",
    "B-track-cv":"A-hold","B-track-ctrv":"A-hold","B-track-stop":"A-hold","WP4-causal":"A-hold",
    "B-selector":"A-auto","B-size":"A-auto","B-selector-size":"A-auto","B-smooth":"A-auto",
    "B-smooth-online":"A-auto","B-adaptive-cv":"A-bounded","B-adaptive-ctrv":"A-bounded",
    "B-size-LiDAR":"A-unfitted","B-Fit-XY":"A-unfitted","B-Fit-XYYaw":"A-unfitted","B-Fit-full":"A-unfitted",
    "JS-Fit":"A-unfitted","JS-Z22":"A-unfitted","B-Z22":"A-unfitted","B-Z-uncertainty":"A-unfitted",
}
THRESH=(.5,.7,.9,.95)


def numeric(x,q):
    return x.quantile(q) if len(x.dropna()) else np.nan


def summarize(g):
    p=g[g["ref_state"].eq("present")]
    m=p[p["predicted"]]
    absent=g[g["ref_state"].eq("outside_reference_lifespan")]
    unknown=g[g["ref_state"].eq("annotation_gap")]
    expected=p["iou"].fillna(0)
    total=g["algo_ms"].fillna(0)+g["read_ms"].fillna(0)
    result=dict(cases=g["case"].nunique(),scenes=g.scene.nunique(),targets=len(p),predictions=len(m),
        coverage=len(m)/len(p) if len(p) else np.nan,iou_all=expected.mean(),iou_matched=m["iou"].mean(),
        iou_median=expected.median(),iou_p10=numeric(expected,.1),xy_avg=m.xy.mean(),xy_p95=numeric(m.xy,.95),
        xyz_avg=m.xyz.mean(),xyz_p95=numeric(m.xyz,.95),yaw_avg=m.yaw.mean(),yaw_p95=numeric(m.yaw,.95),
        wrong_present=p.wrong.notna().sum(),wrong_any=g.wrong.notna().sum(),
        no_reference_lifespan=len(absent),no_reference_gap=len(unknown),pred_when_outside=absent.predicted.sum(),
        pred_when_gap=unknown.predicted.sum(),missing_sensor=(~g.scan).sum(),
        bottom_mae=m.bottom.abs().mean(),bottom_p95=numeric(m.bottom.abs(),.95),
        corner_bottom_mae=m.bottom_corner_mae.mean(),
        w_mae=m.w.abs().mean(),l_mae=m.l.abs().mean(),h_mae=m.h.abs().mean(),
        flips=m.flip.eq(True).sum(),accepted=g.accepted.eq(True).sum(),
        refused=g.accepted.eq(False).sum(),read_p50=numeric(g.read_ms,.5),read_p95=numeric(g.read_ms,.95),
        algo_p50=numeric(g.algo_ms,.5),algo_p95=numeric(g.algo_ms,.95),
        step_p50=numeric(total,.5),step_p95=numeric(total,.95),
        attempts_step_p95=numeric(total[g.accepted.eq(True) | (g.reason.ne("track_lost_add_anchor") & g.reason.notna())],.95))
    for t in THRESH:
        result[f"pass_{t}"]=(expected>=t).mean() if len(p) else np.nan
        result[f"segment_pass_{t}"]=(p.assign(correct=expected>=t).groupby("case").correct.all()).mean() if len(p) else np.nan
    return result


def cluster_ci(g):
    by=g.groupby("scene").delta.agg(["sum","size"])
    if len(by)<5:
        return np.nan, np.nan
    rng=np.random.default_rng(SEED)
    samples=rng.integers(0,len(by),size=(2000,len(by)))
    paired=by.to_numpy()[samples].sum(axis=1)
    return tuple(np.quantile(paired[:,0]/paired[:,1],[.025,.975]))


def pair_summary(g):
    a,b=g.iou_A.fillna(0),g.iou_B.fillna(0)
    common=g.iou_A.notna()&g.iou_B.notna()
    err_delta=g.bottom_B.abs()-g.bottom_A.abs()
    lo,hi=cluster_ci(g)
    return dict(n=len(g),case_count=g["case"].nunique(),scenes=g.scene.nunique(),a=a.mean(),b=b.mean(),delta=g.delta.mean(),
        ci_lo=lo,ci_hi=hi,common=int(common.sum()),delta_common=g.delta[common].mean(),
        a_predictions=g.iou_A.notna().sum(),b_predictions=g.iou_B.notna().sum(),a_wrong=g.wrong_A.notna().sum(),
        b_wrong=g.wrong_B.notna().sum(), wins=(g.delta>1e-9).sum(),regressions=(g.delta< -1e-9).sum(),
        ties=(g.delta.abs()<=1e-9).sum(),abs_bottom_delta=err_delta.mean(),bottom_gt_5cm_worse=(err_delta>.05).sum(),
        bottom_improved=(err_delta< -1e-9).sum(),bottom_worsened=(err_delta>1e-9).sum(),
        bottom_unchanged=(err_delta.abs()<=1e-9).sum(),edge_missed=(g.iou_A.notna() & g.iou_B.isna()).sum(),
        edge_added=(g.iou_A.isna() & g.iou_B.notna()).sum())


def grouped(table, keys, callback):
    rows=[]
    for names,g in table.groupby(keys,dropna=False,sort=True):
        names=names if isinstance(names,tuple) else (names,)
        rows.append({**dict(zip(keys,names)),**callback(g)})
    return pd.DataFrame(rows)


def main(out):
    table=pd.concat([pd.read_csv(out/f"{arm}-frames.csv.gz",low_memory=False) for arm in ("A","B")],
                    ignore_index=True)
    table["predicted"]=table.center_x.notna()
    table["scope"]=np.where(table.scene.eq(MANUAL),"manual-0916","mini")
    grouped(table,["scope","condition","task","arm"],summarize).to_csv(out/"summary.tsv",sep="\t",index=False)
    grouped(table,["scene","condition","task","arm"],summarize).to_csv(out/"by-scene.tsv",sep="\t",index=False)
    horizons=table[table.task.isin(["track","forward"])]
    grouped(horizons,["scope","condition","task","gap","horizon","arm"],summarize).to_csv(out/"by-horizon.tsv",sep="\t",index=False)
    grouped(table[table.task.eq("interp")],["scope","condition","gap","arm"],summarize).to_csv(out/"interp-by-gap.tsv",sep="\t",index=False)
    groups=horizons[horizons.task.eq("track")].assign(tag=lambda df:df.groups.str.split(";")).explode("tag").dropna(subset=["tag"])
    grouped(groups,["scope","tag","arm"],summarize).to_csv(out/"tracking-situations.tsv",sep="\t",index=False)

    present=table[table.ref_state.eq("present")]
    keys=["case","frame"]
    source=present[present.arm.str.startswith("A-")].set_index(["arm",*keys])
    pair_rows=[]
    pair_arms=[]
    metrics=["iou","xy","xyz","yaw","bottom","bottom_corner_mae","wrong","accepted","reason","center_x","center_y","center_z"]
    ids=["case","scene","track","instance","condition","task","gap","frame","sample","horizon","groups","scope"]
    for arm,base in MAPPING.items():
        new=present[present.arm.eq(arm)]
        for task,g in new.groupby("task"):
            ref="A-unfitted" if task=="fit" and base=="A-auto" else base
            initial=source.loc[ref,metrics].reset_index()
            paired=g[ids+metrics].merge(initial,on=keys,suffixes=("_B","_A"),validate="one_to_one")
            if len(paired)!=len(g):
                raise RuntimeError(f"Unpaired intended targets {arm} {task}")
            paired["delta"]=paired.iou_B.fillna(0)-paired.iou_A.fillna(0)
            paired["variant"]=arm
            paired["baseline"]=ref
            pair_rows.append(paired)
            for scope,sub in (
                ("mini",paired[paired.scope.eq("mini")]),("manual-0916",paired[paired.scope.eq("manual-0916")]),
                ("mini-without-0916",paired[paired.scope.eq("mini") & paired.scene.ne("scene-0916")]),
                ("mini-val-retrospective",paired[paired.scene.isin(["scene-0103","scene-0916"])])):
                for condition,result in sub.groupby("condition"):
                    pair_arms.append(dict(scope=scope,condition=condition,task=task,arm=arm,baseline=ref,**pair_summary(result)))
    paired=pd.concat(pair_rows,ignore_index=True)
    pd.DataFrame(pair_arms).to_csv(out/"paired-summary.tsv",sep="\t",index=False)
    paired.to_csv(out/"paired-frames.csv.gz",index=False)
    grouped(paired,["scene","track","instance","condition","variant","task"],pair_summary).to_csv(out/"paired-tracks.tsv",sep="\t",index=False)
    top=pd.concat([g.nsmallest(12,"delta") for _,g in paired.groupby(["variant","task"])])
    top.to_csv(out/"worst-pairs.tsv",sep="\t",index=False)
    top=pd.concat([g.nlargest(12,"delta") for _,g in paired.groupby(["variant","task"])])
    top.to_csv(out/"best-pairs.tsv",sep="\t",index=False)

    def chain(g):
        ps=g.sort_values("frame")
        flags=ps.iou.fillna(0).ge(.5) & ps.ref_state.eq("present")
        prefix=int(np.argmax(~flags)) if (~flags).any() else len(flags)
        p=ps[ps.ref_state.eq("present")]
        longest=max((len(r) for r in "".join("1" if item else "0" for item in flags).split("0")),default=0)
        bad=p[p.iou.fillna(0).lt(.5)]
        return dict(prefix=prefix,longest=longest,min_iou=p.iou.fillna(0).min(),targets=len(p),predictions=p.predicted.sum(),
            first_corrective_frame=None if bad.empty else bad.frame.min(),needs_anchor=not bad.empty,
            last_frame=ps.frame.max(),flags_wrong=p.wrong.notna().sum())
    grouped(horizons[horizons.task.eq("track")],["scene","track","case","arm"],chain).to_csv(out/"tracking-chains.tsv",sep="\t",index=False)

    hist=table[table.scene.eq(MANUAL)]
    hist.to_csv(out/"0916-frames.tsv",sep="\t",index=False)
    grouped(hist,["condition","task","gap","frame","arm"],summarize).to_csv(out/"0916-by-frame.tsv",sep="\t",index=False)
    print("Scored rows",table.shape[0],"paired rows",paired.shape[0],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=ROOT/"results")
    main(parser.parse_args().out)
