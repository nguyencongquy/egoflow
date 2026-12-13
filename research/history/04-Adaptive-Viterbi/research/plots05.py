"""Render cohort comparisons and candidate-stage diagnostic figures."""
import gzip
from collections import defaultdict
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]

def status():
    d=json.loads((ROOT/"results/full/summary.json").read_text())
    arms=["A","B0","B1","B2","B3","B4-smooth"]
    fig,axes=plt.subplots(2,2,figsize=(10,6.6),layout="constrained",sharex=True)
    labels={"clean":"Lịch sử · sạch","noise":"Lịch sử · nhiễu","stress_clean":"Cohort stress · sạch","stress_noise":"Cohort stress · nhiễu"}
    for condition,ax in zip(labels,axes.flat):
        rows={v["method"]:v for v in d if v["condition"]==condition and v["scope"]=="all"}
        counts=[rows[m]["whole"] for m in arms]
        n=rows["A"]["intervals"]
        x=np.arange(len(arms))
        bars=ax.bar(x,100*np.asarray(counts)/n,color=["#91a8b0","#336e8e","#e09560","#e09560","#297b6f","#297b6f"])
        for b,k in zip(bars,counts):
            ax.annotate(f"{k}/{n}",(b.get_x()+b.get_width()/2,b.get_height()),xytext=(0,4),textcoords="offset points",ha="center",fontsize=9)
        ax.set(xticks=x,xticklabels=arms,ylim=(0,88),title=labels[condition],ylabel="Đoạn đạt strict (%)")
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y",alpha=.22)
    fig.savefig(ROOT/"figures/whole-segment.png",dpi=170)

def candidates():
    named=json.loads((ROOT/"results/named/named-diagnosis.json").read_text())
    fig,axes=plt.subplots(1,2,figsize=(9.5,4),layout="constrained",sharey=True)
    for ax,(c,r) in zip(axes,named.items()):
        groups=["original_retained","one_scale_retained","improved_retained"]
        position=np.arange(len(groups))
        n=r["stage"][groups[0]]["targets"]
        for j,(metric,color) in enumerate((("xy","#5893ae"),("strict","#21776c"))):
            v=[r["stage"][k][metric] for k in groups]
            bars=ax.bar(position+(.19 if j else -.19),v,width=.38,color=color,label="Đủ strict" if j else "XY ≤ 0,30 m")
            for b,k in zip(bars,v):
                ax.annotate(str(k),(b.get_x()+b.get_width()/2,k),xytext=(0,4),textcoords="offset points",ha="center",fontsize=9)
        ax.set(title=f"Ca {c[-2:]} · {n} hộp giữa",xticks=position,xticklabels=["Lưới cũ","Hợp một lưới","Hợp đa tỷ lệ"],
               ylim=(0,16),ylabel="Khung có ít nhất một ứng viên đạt")
        ax.spines[["top","right"]].set_visible(False)
        ax.legend(frameon=False,loc="upper left")
    fig.savefig(ROOT/"figures/candidate-recall.png",dpi=170)

if __name__=="__main__":
    (ROOT/"figures").mkdir(exist_ok=True)
    status()
    candidates()
