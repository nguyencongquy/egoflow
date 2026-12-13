"""Build a portable offline diagnosis with numeric geometry and no sensor images."""
import json
from collections import defaultdict
from pathlib import Path

from n1_02b.contract import yaw_from_quat
from io_data import ROOT, load
from run05 import read

def build():
    p=ROOT/"results/named"
    source={r["case"]:r for r in read(p/"predictions.jsonl.gz")}
    scores=defaultdict(lambda:defaultdict(list))
    for m in read(p/"scores-frames.jsonl.gz"):
        if m["method"] in ("A","B0","B1","B2","B3","B4-smooth"):
            scores[m["case"]][m["method"]].append(m)
    labels={"case-03":("03/08 · Xe vào cua","Kiểm F16, F20 và F21 trên ảnh đúng timestamp. Chọn thêm một mốc trước khi duyệt đường qua cua."),
            "case-04":("04 · Xe giảm tốc","Kiểm F12 và các khung lân cận. Dùng cùng ID trước và sau khi xe giảm tốc rồi đặt thêm mốc."),
            "0655":("0655 · Đối chứng gần tĩnh","Giữ Auto. Nếu đã có F0/F40, xem F20 và chỉ thêm mốc khi cần."),
            "bus":("0916 · Bus ngoài phạm vi","Giữ bản nháp Auto. Kiểm hình học thân bus và lớp trước khi đề xuất một mốc ở F5.")}
    data={}
    extent=0
    for case,(title,action) in labels.items():
        r=source[case]
        start,end=r["prior"][0][0],r["prior"][-1][0]
        ox,oy=[(a+b)*.5 for a,b in zip(start[:2],end[:2])]
        def pos(x,y):
            nonlocal extent
            a,b=x-ox,y-oy
            extent=max(extent,abs(a),abs(b))
            return [round(a,3),round(b,3)]
        def cuboid(values):
            c,d,q=values
            return [*pos(*c[:2]),round(d[0],3),round(d[1],3),round(yaw_from_quat(q),4)]
        lattice={}
        for key,layers in r.get("lattice",{}).items():
            lattice[key]=[[dict(id=h["id"],xy=pos(h["x"],h["y"]),yaw=round(h["yaw"],3),n=h["support"],
                                faces=h["faces"],cost=round(h["cost"],3),z=round(h["z"]-start[2],3),tangent=h["tangent"])
                           for h in layer] for layer in layers]
        methods={}
        for method,rows in scores[case].items():
            d=r["decisions"].get(method,{})
            terms=d.get("winner_cost_terms",[])
            legacy=r.get("legacy_diagnostics",{}).get("winner",{}) if method=="B0" else {}
            terms=legacy.get("terms",terms)
            methods[method]=dict(path=d.get("path"),runner=d.get("runner"),reason=d.get("reason",r["reason"]),gates=d.get("gates",{}),
                        terms=terms,cost=d.get("best",legacy.get("cost")),support=d.get("support"),margin=d.get("margin"),
                        frames=[dict(box=cuboid(x["box"]),ref=cuboid(x["ref"]),iou=round(x["iou"],3),ok=x["ok"],
                                     xyz=round(x["xyz"],2),yaw=round(x["yaw"],2),emit=x["proposed"]) for x in rows])
        data[case]=dict(label=title,action=action,left=r["a"],right=r["b"],review=r["review"],lattice=lattice,
                        methods=methods,prior=[cuboid(b) for b in r["prior"]],time=r.get("time",[]))
    bundle=dict(cases=data,extent=max(14,round(extent)+4))
    html=(ROOT/"research/demo05.html").read_text().replace("%%DATA%%",json.dumps(bundle,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c"))
    (ROOT/"DEMO_VI.html").write_text(html)

if __name__=="__main__":
    build()
