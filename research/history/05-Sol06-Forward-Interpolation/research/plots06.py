"""Generate artifact-ready geometry summary plots."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    r=json.loads((ROOT/"results/full/horizons.json").read_text())
    w=json.loads((ROOT/"results/full/summary.json").read_text())
    fig,axes=plt.subplots(1,2,figsize=(11.5,4.2),layout="constrained")
    palette={"A":"#496d93","Track":"#087368","S02":"#ae7950","auto":"#496d93","B0-multi":"#ae7950","Combined":"#087368"}
    for mode,m,name in (("P","A","P · Giữ global"),("T","S02","T · Sol 02"),("T","Track","T · Tracker mới")):
        x=[g for g in r if g["panel"]=="cold" and g["method"]==m and g["mode"]==mode]
        axes[0].plot([g["h"] for g in x],[100*g["strict"]/g["required"] for g in x],label=name,color=palette[m])
    axes[0].set(title="Mốc đầu · strict từng khung",xlabel="Offset theo bước",ylabel="Hộp đạt / hộp có tham chiếu (%)",ylim=(0,100))
    for m,n in (("auto","Auto 58942"),("B0-multi","Adaptive Sol 04"),("Combined","Kết hợp mới")):
        for c,ls in (("clean","-"),("noise","--")):
            rows=sorted((x for x in w if x["mode"]=="I" and x["scope"]=="all" and x["panel"]=="I-common20"
                         and x["condition"]==c and x["method"]==m),key=lambda r:r["gap"])
            axes[1].plot([g["gap"] for g in rows],[100*g["whole"]/g["n"] for g in rows],
                         label=n+(" · nhiễu" if c=="noise" else ""),color=palette[m],ls=ls,marker=".")
    axes[1].set(title="Hai mốc · strict toàn đoạn trên cùng 124 track",xlabel="Khoảng cách hai đầu (bước)",ylabel="Đoạn đạt / đoạn yêu cầu (%)",ylim=(0,100))
    for ax in axes:
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(alpha=.2)
        ax.legend(frameon=False,fontsize=8)
    (ROOT/"figures").mkdir(exist_ok=True)
    fig.savefig(ROOT/"figures/forward-and-interpolation.png",dpi=170)
