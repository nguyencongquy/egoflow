"""Build a private-data-free, self-contained Vietnamese replay."""
from collections import defaultdict
import csv
from pathlib import Path
import numpy as np

from anchor04 import check
from io_data import ROOT, load, mini, special_cases
from policy04 import advice
from verify04 import rows

def make():
    out=ROOT/"results"
    ds=mini()
    named={r["id"]:r for r in special_cases(ds)}
    raw={(r["id"],r["condition"]):r for r in rows(out/"adaptive-decisions.jsonl.gz")}
    scored=load(out/"adaptive-cases.json")
    by_segment=load(out/"adaptive-by-segment.json")
    passing={r["id"] for r in by_segment if r["method"]=="multi" and r["condition"]=="clean" and r["total"]==r["pass_count"]}
    static=next(r for r in raw.values() if r["condition"]=="clean" and r["id"] in passing and r["diagnostics"]["reason"]=="static_preserved")
    for r in rows(out/"adaptive-frames.jsonl.gz"):
        if r["id"]==static["id"] and r["condition"]=="clean":
            scored.setdefault("static",{}).setdefault(r["method"],[]).append(r)
    # Use a real, sparse anchor trial to demonstrate abstention.
    candidates=[(r["id"],r["left"]) for r in raw.values() if r["condition"]=="clean"]
    chosen=None
    for key,_ in candidates:
        r=raw[key,"clean"]
        s=ds[r["scene"]]
        q=check(r["prior"][0],r["category"],s["frames"][r["left"]],s["root"])
        if q["action"]=="insufficient_evidence":
            chosen=r
            break
    if not chosen:
        raise ValueError("Abstention fixture missing")
    for r in rows(out/"adaptive-frames.jsonl.gz"):
        if r["id"]==chosen["id"] and r["condition"]=="clean":
            scored.setdefault("abstain",{}).setdefault(r["method"],[]).append(r)
    labels={
      "static":("Xe gần đứng yên","Giữ hình học nền. Kiểm tra một khung giữa nếu cần xác nhận."),
      "0655":("0655 · Đoạn dài","Đã có F0/F40 thì kiểm tra F20. Nếu hộp sai, đặt mốc và chạy lại đoạn."),
      "bus":("0916 · Xe buýt rẽ","Kiểm F5, rồi đối chiếu loại xe và thân xe ở F6. Xác nhận ID trước khi thêm mốc."),
      "case-03":("03/08 · Xe vào cua","Cùng một xe. Kiểm ID và hình học ở F16, F20, F21 trước khi chấp nhận bản nháp."),
      "case-04":("04 · Xe đổi tốc độ","Kiểm frame giữa, theo dõi cùng xe qua đoạn đổi tốc và đặt lại mốc bằng tay."),
      "abstain":("LiDAR thưa · Cần kiểm tra","Dùng ảnh đồng bộ hoặc đặt mốc thứ hai. Chưa đủ điểm để gợi ý chỉnh hình học.")}
    data={}
    for key,(label,action) in labels.items():
        r=static if key=="static" else chosen if key=="abstain" else raw[key,"named_clean" if key=="0655" else "manual"]
        left,right=r["left"],r["right"]
        s=ds[r["scene"]]
        q=check(r["prior"][0],r["category"],s["frames"][left],s["root"])
        clock=[f["ts"] for f in s["frames"]]
        step,_,_=advice(clock,[(left,r["prior"][0])],q["action"])
        mid=min(range(left+1,right),key=lambda i:(abs(clock[i]-(clock[left]+clock[right])/2),i))
        projected={}
        origin=r["prior"][0][0]
        compress=lambda b: [round(b[0][0]-origin[0],3),round(b[0][1]-origin[1],3),b[1],
                            float(np.arctan2(2*(b[2][0]*b[2][3]+b[2][1]*b[2][2]),1-2*(b[2][2]**2+b[2][3]**2)))] if b else None
        for method in ("auto","multi","single"):
            projected[method]=[dict(f=v["frame"],iou=round(v["iou"],4),xyz=round(v["xyz"],3),
                                    yaw=round(v["yaw"],2),ok=v["ok"],proposal=v["proposed"],
                                    box=compress(v["box"]),ref=compress(v["ref"])) for v in scored[key][method]]
        data[key]=dict(label=label,action=action,left=left,right=right,mid=mid,
           jump=step,jumpSeconds=round((clock[step]-clock[left])/1e6,2),quality=q,
           anchors=[compress(r["prior"][0]),compress(r["prior"][-1])],frames=projected,
           fallback=r["diagnostics"]["reason"],margin=r["diagnostics"].get("margin"))
    with (ROOT/"full/gap-curve.csv").open() as f:
        gap=[(int(r["gap"]),float(r["pass_strict"]),float(r["pass095"])) for r in csv.DictReader(f)
             if r["condition"]=="clean" and r["from_start"]=="True"]
    with (ROOT/"full/rollout-summary.csv").open() as f:
        budget=[(int(r["anchor_plus_edit"]),float(r["auto_rate"]),r["policy"]) for r in csv.DictReader(f)
                if r["condition"]=="clean" and r["policy"] in ("frames-6","speed-yaw","B-logistic-0.1","fixed-development")]
    import json
    payload=json.dumps(dict(cases=data,gap=gap,budget=budget),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    (ROOT/"DEMO_VI.html").write_text((ROOT/"research/demo04.html").read_text().replace("%%DATA%%",payload))
if __name__=="__main__":
    make()
