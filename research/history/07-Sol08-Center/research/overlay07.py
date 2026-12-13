"""Local-only LiDAR BEV and six-camera contact sheets for observed and failed updates."""
from collections import defaultdict
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
from scipy.spatial.transform import Rotation
from archive06 import records
from io_data import ROOT,dump,load,mini
from sensors07 import SweepIndex,lidar
from adaptive04 import read_scan
from demo06 import camera_index,project,PAIRS
from n1_02b.contract import yaw_from_quat

TEAL="#33ecbc"; BLUE="#53b9ff"; ORANGE="#ff9b58"; T2="#f095ee"

def render_bev(points,center,boxes):
    im=Image.new("RGB",(420,250),"#122126")
    g=ImageDraw.Draw(im)
    def xy(p):
        return 210+11*(p[0]-center[0]),130-11*(p[1]-center[1])
    for q in range(-15,16,5):
        x,y=xy((center[0]+q,center[1]+q))
        g.line((x,0,x,250),fill="#2c4449")
        g.line((0,y,420,y),fill="#2c4449")
    if points is not None:
        near=points[(abs(points[:,0]-center[0])<19)&(abs(points[:,1]-center[1])<12)&(abs(points[:,2]-center[2])<2)]
        for p in near:
            g.point(xy(p),fill="#b4c2c3")
    for b,color in boxes:
        if b is None:
            continue
        w,l,h=b[1]
        pts=np.array([[x*l/2,y*w/2,0] for x,y in ((1,1),(-1,1),(-1,-1),(1,-1))])
        pos=Rotation.from_quat(b[2],scalar_first=True).apply(pts)+b[0]
        corners=[xy(p) for p in pos]
        g.line(corners+corners[:1],fill=color,width=2)
    g.line((12,234,67,234),fill="white")
    g.text((10,216),"5 m",fill="white")
    return im

def cameras(scene,frame,boxes,index):
    img=Image.new("RGB",(1260,505),"#142329")
    for j,(ch,(path,cal,ego,ts)) in enumerate(sorted(index.get(frame["sample"],{}).items())):
        if not path.exists(): continue
        pic=Image.open(path).convert("RGB")
        W,H=pic.size; pic.thumbnail((420,236))
        K=np.diag([pic.width/W,pic.height/H,1.])@np.asarray(cal["camera_intrinsic"])
        draw=ImageDraw.Draw(pic)
        for b,c in boxes:
            p=project(b,K,cal,ego)
            if p is None: continue
            for i,k in PAIRS:
                if p[i] and p[k]:
                    draw.line([tuple(p[i]),tuple(p[k])],fill=c,width=2)
        draw.rectangle((0,0,235,18),fill="black")
        draw.text((5,3),f"{ch} / {(ts-frame['ts'])/1000:+.1f} ms",fill="white")
        img.paste(pic,((j%3)*420,(j//3)*252))
    return img

def main():
    out=ROOT/"results"
    req={p["id"]:p for p in load(out/"roll-requests.json")}
    jobs={p["id"]:p for p in records(out/"roll-predictions.jsonl.gz")}
    ds=mini(); sweeps=SweepIndex()
    fs=[r for r in records(out/"roll-scores.jsonl.gz") if r["offset"]==1 and r["groups"]==["historical50"]]
    recorded=defaultdict(dict)
    for v in fs: recorded[v["id"]][v["arm"]]=v
    picked={k:"accepted_T2_failure" for k,v in recorded.items() if v["T2"]["state"]=="observed"}
    first=[(k,v) for k,v in recorded.items() if v["T20"]["ok"] and not v["hold"]["ok"]]
    for k,v in first: picked[k]="sweep_rescue"
    for k,v in recorded.items():
        if v["T20-time"]["ok"] and not v["hold"]["ok"]:
            picked.setdefault(k,"sweep_rescue_time")
    for k,v in sorted(recorded.items()):
        if not v["T20"]["ok"] and k not in picked and v["T2"]["reason"]=="sensor_sparse":
            picked[k]="remaining_failure"
            break
    scenes={key:ds[req[key]["scene"]] for key in picked}
    keys={s["frames"][req[key]["a"]+1]["sample"] for key,s in scenes.items()}
    ix=camera_index(keys); result=[]
    for ord0,(key,why) in enumerate(picked.items(),1):
        rq=req[key]; scene=scenes[key]; a=rq["a"]; frames=scene["frames"]; refs=scene["truth"][rq["track"]]
        item=jobs[key]; f1=recorded[key]
        arm="T20-time" if why=="sweep_rescue_time" else "T20"
        track={v["frame"]:v for v in item["modes"][arm]["rows"]}
        mid=[v for v in item["modes"][arm]["intermediate"] if v["before"]==a+1]
        base=rq["anchors"][str(a)]
        fig=Image.new("RGB",(1260,840),"#142329"); d=ImageDraw.Draw(fig)
        d.text((10,8),f"{str(ord0).zfill(2)} | {why} | {rq['scene']} | relative F0={a}. Blue hold, pink T2, green {arm}, orange reference.",fill="white")
        seq=[(f"F0 / F{a}",lidar(scene,frames[a]),[(base,BLUE)]),
             ("Intermediate sweep, no box label",read_scan(sweeps.root,mid[len(mid)//2]["packet"]) if mid else None,
              [(base,BLUE),(mid[len(mid)//2]["box"],TEAL)] if mid else [(base,BLUE)]),
             (f"F1 / F{a+1}",lidar(scene,frames[a+1]),[(base,BLUE),(f1["T2"]["geometry"],T2),(f1[arm]["geometry"],TEAL),(refs[a+1][0],ORANGE)])]
        origin=base[0]
        for j,(title,cloud,bxs) in enumerate(seq):
            d.text((10+j*420,32),title,fill="white")
            fig.paste(render_bev(cloud,origin,bxs),(j*420,48))
        fig.paste(cameras(scene,frames[a+1],[(base,BLUE),(f1["T2"]["geometry"],T2),(f1[arm]["geometry"],TEAL),(refs[a+1][0],ORANGE)],ix),(0,334))
        outpath=ROOT/"local-only"/f"contact-{ord0:02d}.jpg"
        fig.save(outpath,quality=88)
        later=Image.new("RGB",(1260,285),"#142329"); ink=ImageDraw.Draw(later)
        for j,delta in enumerate((4,8,16)):
            i=a+delta
            ink.text((10+j*420,8),f"+{delta} / F{i}",fill="white")
            later.paste(render_bev(lidar(scene,frames[i]),origin,[(base,BLUE),(track[i]["box"],TEAL),(refs[i][0],ORANGE)]),(j*420,28))
        later.save(ROOT/"local-only"/f"later-{ord0:02d}.jpg",quality=88)
        result.append(dict(id=key,case=why,arm=arm,scene=rq["scene"],a=a,b=a+1,sheet=outpath.name,later=f"later-{ord0:02d}.jpg",
            support={m:v.get("support") for m,v in f1.items()}, scores={m:{k:v.get(k) for k in ("ok","iou","xy","yaw","state","rival")} for m,v in f1.items()}))
    dump(out/"contact-index.json",result)
    html=['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Kiểm tra bước đầu</title>',
          '<style>body{font:17px/1.5 system-ui;background:#edf4f3;color:#16313a;max-width:1260px;margin:auto;padding:20px}img{width:100%;height:auto}button{padding:7px}article{margin:28px 0}</style>',
          '<h1>Kiểm tra cập nhật LiDAR ở bước đầu</h1><p>Xanh dương giữ mốc, hồng T2, xanh lá nhánh sweep ghi ở đầu ảnh, cam tham chiếu. Hàng trên cho F0, sweep giữa và F1. Sáu camera dùng pose và timestamp riêng.</p>']
    for row in result:
        title={"accepted_T2_failure":"T2 chấp nhận nhưng trượt", "sweep_rescue":"Sweep cứu hộp F1","sweep_rescue_time":"Sweep theo nhịp 0,18 s cứu hộp F1", "remaining_failure":"Thiếu quan sát, vẫn trượt"}[row["case"]]
        html.append(f'<article><h2>{title} · {row["scene"]} · F{row["a"]} → F{row["b"]}</h2><img src="local-only/{row["sheet"]}" alt="LiDAR và sáu camera"/><details><summary>Khung +4, +8, +16</summary><img src="local-only/{row["later"]}" alt="Các khung sau"/></details></article>')
    (ROOT/"CONTACT_SHEETS_VI.html").write_text("\n".join(html))

if __name__=="__main__":
    main()
