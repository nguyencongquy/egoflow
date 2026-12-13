"""Draw all arms in global BEV in the same axes using evaluation-only references."""
from __future__ import annotations
import argparse
import gzip
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
import numpy as np
import pandas as pd

from common import ROOT, MANUAL, local_rotation, load

STYLE={"A-hold":("#d15443","Giữ vị trí"),"B-track":("#176da8","B LiDAR"),
       "B-track-cv":("#947c28","B LiDAR CV"),"GT":("#2f8a54","Tham chiếu")}


def corners(box):
    w,l,_=box["size_wlh"]
    relative=np.array([[l/2,w/2,0],[l/2,-w/2,0],[-l/2,-w/2,0],[-l/2,w/2,0]])
    return local_rotation(box["rotation_wxyz"]).apply(relative)[:,:2]+box["center_xyz"][:2]


def unpack(r):
    return {"size_wlh":[r.size_w,r.size_l,r.size_h],"center_xyz":[r.center_x,r.center_y,r.center_z],
            "rotation_wxyz":[r.q_w,r.q_x,r.q_y,r.q_z]}


def study(out):
    both=pd.concat([pd.read_csv(out/f"{arm}-frames.csv.gz",low_memory=False) for arm in ("A","B")])
    refs=load(out/"reference-only.json")
    track=both[(both.scene==MANUAL)&(both.task=="track")]
    fig,axes=plt.subplots(1,3,figsize=(12,4.1),constrained_layout=True)
    for ax,idx in zip(axes,(4,6,10)):
        frame=track[track.frame==idx].set_index("arm")
        gt=refs["frames"][MANUAL][str(idx)][frame.iloc[0].instance]
        boxes={"GT":gt,**{arm:unpack(frame.loc[arm]) for arm in STYLE if arm!="GT"}}
        origin=np.asarray(gt["center_xyz"][:2])
        for arm,(color,title) in STYLE.items():
            b=boxes[arm]
            poly=corners(b)-origin
            ax.add_patch(Polygon(poly,closed=True,edgecolor=color,facecolor=color+"1A",lw=1.6,label=title))
            tip=(poly[0]+poly[1])/2
            xy=np.asarray(b["center_xyz"][:2])-origin
            ax.annotate("",xy=tip,xytext=xy,arrowprops={"arrowstyle":"->","color":color,"lw":1.2})
        ax.set(xlim=(-29,12),ylim=(-12,21),aspect="equal",title=f"Bus-001 · F{idx}",xlabel="X global tương đối (m)")
        ax.grid(alpha=.22)
    axes[0].set_ylabel("Y global tương đối (m)")
    axes[-1].legend(loc="upper right",fontsize=7)
    fig.savefig(out/"0916-tracking-bev.png",dpi=150)
    plt.close(fig)

    pairs=pd.read_csv(out/"worst-pairs.tsv",sep="\t")
    worst=pairs[(pairs.variant=="B-track")&(pairs.scope=="mini")].head(3)
    fig,axes=plt.subplots(1,len(worst),figsize=(11.4,3.8),constrained_layout=True)
    for ax,(_,x) in zip(axes,worst.iterrows()):
        gt=refs["frames"][x.scene][str(x.frame)][x.instance]
        origin=np.asarray(gt["center_xyz"][:2])
        polygon=[corners(gt)-origin]
        boxes=[("GT",gt)]
        for arm in ("A-hold","B-track"):
            row=both[(both["case"]==x["case"]) & (both.frame==x.frame) & (both.arm==arm)].iloc[0]
            boxes.append((arm,unpack(row)))
        for arm,box in boxes:
            color,title=STYLE[arm]
            poly=corners(box)-origin
            polygon.append(poly)
            ax.add_patch(Polygon(poly,closed=True,edgecolor=color,facecolor=color+"1A",lw=1.6,label=title))
        pts=np.concatenate(polygon)
        ax.set(xlim=(pts[:,0].min()-1,pts[:,0].max()+1),ylim=(pts[:,1].min()-1,pts[:,1].max()+1),
               aspect="equal",title=f"{x.scene} · {x.track} · F{x.frame}",xlabel="X (m)")
        ax.grid(alpha=.22)
    axes[0].set_ylabel("Y (m)")
    axes[-1].legend(loc="best",fontsize=7)
    fig.savefig(out/"worst-tracking-bev.png",dpi=150)
    plt.close(fig)

    groups=[("B-Fit-full",0,1,"Fit XY/yaw/Z"),("B-Z-uncertainty",0,2,"Chạm đất theo bất định")]
    chosen=pairs[pairs.scope.eq("mini")].set_index("variant")
    if not all(arm in chosen.index for arm,_,_,_ in groups):
        return
    fig,axes=plt.subplots(1,2,figsize=(10,4.0),constrained_layout=True)
    palettes={"GT":("#2f8a54","Tham chiếu"),"A-unfitted":("#d15443","Auto"),"B":("#176da8","B")}
    signs=np.array([[1,1,-1],[1,-1,-1],[-1,-1,-1],[-1,1,-1],
                    [1,1,1],[1,-1,1],[-1,-1,1],[-1,1,1]])
    for ax,(arm,u,v,title) in zip(axes,groups):
        x=chosen.loc[arm].iloc[0]
        gt=refs["frames"][x.scene][str(x.frame)][x.instance]
        origin=np.asarray(gt["center_xyz"])
        polygons=[]
        for name,row_arm in (("GT",None),("A-unfitted","A-unfitted"),("B",arm)):
            if row_arm is None:
                box=gt
            else:
                row=both[(both["case"]==x["case"]) & (both.frame==x.frame) & (both.arm==row_arm)].iloc[0]
                box=unpack(row)
            w,l,h=box["size_wlh"]
            local=signs*np.array([l,w,h])/2
            xyz=local_rotation(box["rotation_wxyz"]).apply(local)+box["center_xyz"]-origin
            shape=xyz[:,[u,v]]
            from scipy.spatial import ConvexHull
            poly=shape[ConvexHull(shape).vertices]
            color,label=palettes[name]
            ax.add_patch(Polygon(poly,closed=True,edgecolor=color,facecolor=color+"1A",lw=1.6,label=label))
            polygons.append(poly)
        points=np.concatenate(polygons)
        ax.set(xlim=(points[:,0].min()-.6,points[:,0].max()+.6),ylim=(points[:,1].min()-.5,points[:,1].max()+.5),
               aspect="equal",title=f"{title} · {x.scene} F{x.frame}",xlabel="X (m)",ylabel=("Y (m)" if v==1 else "Z (m)"))
        ax.grid(alpha=.22)
        ax.legend(loc="best",fontsize=8)
    fig.savefig(out/"worst-fit-z.png",dpi=150)
    plt.close(fig)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    study(p.parse_args().out)
