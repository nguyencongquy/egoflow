"""Build a private local camera sheet and a self-contained scored box replay."""
from collections import defaultdict
import math,json,unicodedata
from pathlib import Path
from PIL import Image,ImageDraw
from archive06 import records
from common08 import S07
from io_data import ROOT,load,dump,mini
from overlay07 import cameras,camera_index,render_bev,ORANGE,TEAL,T2,BLUE
from sensors07 import lidar

def rows(path):
    result=defaultdict(dict)
    for r in records(path): result[r["id"]][r["arm"]]=r
    return result

def choose(out):
    data=rows(out/"pairs-scores.jsonl.gz")
    candidates={"rescue":[],"regression":[],"unresolved":[]}
    for k,arms in data.items():
        r=arms["guard"]; b=arms["B1"]; hold=arms["hold"]
        if "observable" in r["groups"] and r["ok"] and not b["ok"] and not r["rival"]:
            candidates["rescue"].append(k)
        if "near_static" in r["groups"] and hold["ok"] and not r["ok"]:
            candidates["regression"].append(k)
        if "observable" in r["groups"] and not r["ok"] and r["rival"]:
            candidates["unresolved"].append(k)
    return {name:(min(vals),data[min(vals)]) for name,vals in candidates.items() if vals}

def main():
    out=ROOT/"results"; gallery=ROOT/"local-only"; gallery.mkdir(exist_ok=True)
    ds=mini()
    chosen=choose(out)
    index={q["id"]:q for q in load(out/"pairs-requests.json")}
    sets={}
    images=[]
    labels={"rescue":"Cứu strict F1","regression":"Mất hộp gần tĩnh","unresolved":"Nghi nhầm xe"}
    for label,(key,arms) in chosen.items():
        ref=arms["guard"]["ref"]; q=index[key]; s=ds[q["scene"]]; a=q["a"]
        title=labels[label]+" · "+q["scene"]
        sets[title]=[dict(frame=a+1,hold=arms["hold"]["box"],baseline=arms["B1"]["box"],selected=arms["guard"]["box"],
                          reference=ref,ok=arms["guard"]["ok"],xy=arms["guard"]["xy"],yaw=arms["guard"]["yaw"],iou=arms["guard"]["iou"])]
        images.append((title,q["scene"],a+1,sets[title][0],arms["guard"]["rival"]))
    names={r["id"]:r for r in load(out/"intervals-requests.json") if r["tag"] in ("case-03","case-04")}
    i_by=defaultdict(dict)
    for r in records(out/"intervals-scores.jsonl.gz"):
        if r["id"] in names and r["arm"] in ("auto","Bilateral","Center-Bilateral"):
            i_by[r["id"],r["frame"]][r["arm"]]=r
    for (key,f),arm in i_by.items():
        q=names[key];new=arm["Center-Bilateral"];tag=q["tag"]
        item=dict(frame=f,hold=q["anchors"][str(q["a"])],baseline=arm["Bilateral"]["box"],selected=new["box"],
                  reference=new["ref"],ok=new["ok"],xy=new["xy"],yaw=new["yaw"],iou=new["iou"])
        sets.setdefault(f"I · {tag}",[]).append(item)
        if (tag=="case-03" and f in (15,16)) or (tag=="case-04" and f in (7,12,16,19)):
            images.append((f"I · {tag}",q["scene"],f,item,new["rival"]))
    case=load(out/"case-checks.json")["sweep_rescue"]
    by=defaultdict(dict)
    for r in case: by[r["frame"]][r["arm"]]=r
    for f,layers in sorted(by.items()):
        old=layers["T20-time"];new=layers["guard"];rq=old["id"]
        q=next(r for r in load(out/"roll-requests.json") if r["id"]==rq)
        item=dict(frame=f,hold=q["anchors"][str(q["a"])],baseline=old["box"],selected=new["box"],reference=new["ref"],
                  ok=new["ok"],xy=new["xy"],yaw=new["yaw"],iou=new["iou"])
        sets.setdefault("T · 0103 · sweep cứu F1",[]).append(item)
        if f in (1,4): images.append(("T · sweep cứu F1","scene-0103",f,item,old["rival"]))
        pitem=dict(frame=f,hold=q["anchors"][str(q["a"])],baseline=q["anchors"][str(q["a"])],
                   selected=q["anchors"][str(q["a"])],reference=new["ref"],ok=None,xy=None,yaw=None,iou=None)
        sets.setdefault("P · 0103 · world hold",[]).append(pitem)
    known=load(S07/"results/rival-review.json")
    for k,item in enumerate(known):
        sc=ds[item["scene"]]
        old=next(r for r in records(S07/"results/intervals-scores.jsonl.gz") if r["scene"]==item["scene"] and r["frame"]==item["frame"] and r["arm"]==item["arm"] and r["rival"])
        a=old["frame"]
        images.append(("I · nghi bám xe cạnh",item["scene"],a,dict(hold=None,baseline=None,selected=old["geometry"],reference=old["ref"]),old["rival"]))
    rgb=camera_index({ds[scene]["frames"][i]["sample"] for _,scene,i,_,_ in images})
    entries=[]
    for n,(title,scene,i,item,rival) in enumerate(images):
        s=ds[scene];f=s["frames"][i]
        palette=[(item.get("hold"),BLUE),(item.get("baseline"),T2),(item["selected"],TEAL),(item["reference"],ORANGE)]
        if rival:
            palette.append((s["truth"][rival][i][0],"#ffef78"))
        image=Image.new("RGB",(1260,794),"#142329")
        title_ascii=unicodedata.normalize("NFKD",title.replace("·","|").replace("đ","d")).encode("ascii","ignore").decode()
        ImageDraw.Draw(image).text((10,8),f"{title_ascii} | {scene} | F{i}",fill="white")
        image.paste(render_bev(lidar(s,f),item["reference"][0],palette),(420,28))
        image.paste(cameras(s,f,palette,rgb),(0,288))
        file=f"case-{n+1:02d}.jpg"
        image.save(gallery/file,quality=87)
        entries.append(dict(title=title,scene=scene,frame=i,image=file))
    page=['<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Ảnh kiểm SOL08</title>',
          '<style>body{font:16px/1.5 system-ui;max-width:1260px;margin:auto;padding:20px;background:#edf4f3;color:#16313a}img{width:100%}</style>',
          '<h1>Kiểm ảnh LiDAR và sáu camera</h1><p>Lam giữ mốc, hồng baseline, xanh nhánh chọn, cam tham chiếu, vàng xe cạnh. Các ảnh được dựng sau khi khóa dự đoán.</p>']
    for row in entries:
        page.append(f'<details><summary>{row["title"]} · {row["scene"]} F{row["frame"]}</summary><img src="local-only/{row["image"]}" alt="BEV và sáu camera"></details>')
    (ROOT/"CONTACT_SHEETS_VI.html").write_text("\n".join(page))
    dump(out/"demo-selection.json",dict(selection={k:v[0] for k,v in chosen.items()},images=entries,
         rule="Lexically first observable guard rescue vs B1, near-static guard regression vs hold, and observable guard rival on a failed box. Named diagnostics separate."))
    template=(ROOT/"research/viewer08.template.html").read_text()
    def html(content):
        return template.replace("/* PAYLOAD */",json.dumps(content,ensure_ascii=False,separators=(",",":")))+"\n"
    (ROOT/"DEMO_VI.html").write_text(html(sets))
    public={k:v for k,v in sets.items() if not k.startswith("I · case")}
    (ROOT/"scratch"/"demo-public.html").write_text(html(public))

if __name__=="__main__":
    main()
