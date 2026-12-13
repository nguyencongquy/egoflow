"""Review two named intervals and export calibrated rival-overlap sheets."""
from pathlib import Path
from PIL import Image, ImageDraw
from archive06 import records
from evaluate07 import grade
from io_data import ROOT, dump, load, mini
from overlay07 import cameras, camera_index, render_bev, ORANGE, TEAL, T2
from sensors07 import lidar

def main():
    ds=mini()
    out=ROOT/"results"
    requests={q["id"]:q for q in load(out/"intervals-requests.json")}
    files={}
    named=[]
    for r in records(out/"intervals-predictions.jsonl.gz"):
        case=requests[r["id"]]
        tag=case.get("tag")
        if tag not in ("case-03","case-04"): continue
        by={k:{v.get("f",v.get("frame")):v for v in vals} for k,vals in r["modes"].items()}
        truth=ds[case["scene"]]["truth"][case["track"]]
        for i in ((15,16) if tag=="case-03" else (7,12,16,17,18,19)):
            v=by["Bilateral"][i]
            named.append(dict(tag=tag,frame=i,auto=grade(by["auto"][i]["box"],truth[i][0]),
                 B0=grade(by["B0-multi"][i]["box"],truth[i][0]),Combined=by["Combined"][i],
                 Bilateral=v,final=grade(v["box"],truth[i][0])))
    dump(out/"named-hypotheses.json",named)
    for r in records(out/"intervals-scores.jsonl.gz"):
        scene=r["scene"]
        if r["arm"] not in ("Combined","Bilateral") or not r["rival"] or scene not in ("scene-0103","scene-0916"):
            continue
        if scene not in files:
            files[scene]=r
    index=camera_index({ds[name]["frames"][r["frame"]]["sample"] for name,r in files.items()})
    count=[]
    for i,(name,r) in enumerate(sorted(files.items()),1):
        sc=ds[name]; frame=sc["frames"][r["frame"]]
        pred,ref,riv=r["geometry"],r["ref"],sc["truth"][r["rival"]][r["frame"]][0]
        palette=[(pred,TEAL),(ref,ORANGE),(riv,T2)]
        photo=Image.new("RGB",(1260,793),"#142329")
        ImageDraw.Draw(photo).text((12,7),f"{name} / F{r['frame']} / {r['arm']} | green predicted, orange target, pink rival",fill="white")
        photo.paste(render_bev(lidar(sc,frame),ref[0],palette),(420,30))
        photo.paste(cameras(sc,frame,palette,index),(0,288))
        file=f"rival-{i:02d}.jpg"
        photo.save(ROOT/"local-only"/file,quality=88)
        count.append(dict(scene=name, frame=r["frame"],arm=r["arm"],file=file, predicted_iou=r["iou"],rival_iou=grade(pred,riv)["iou"]))
    dump(out/"rival-review.json",count)
    page=ROOT/"RIVAL_REVIEW_VI.html"
    headings=['<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Ca nghi trùng đối thủ</title>',
     '<style>body{font:16px/1.5 system-ui;max-width:1260px;margin:auto;padding:20px;background:#edf4f3;color:#16313a}img{width:100%}</style>',
     '<h1>Kiểm ca nghi trùng đối thủ ở nội suy</h1><p>Cam là xe mục tiêu, hồng là xe đối thủ, xanh là hộp dự đoán. Hộp nằm gần đối thủ trong một frame chưa đủ để xác nhận đổi ID cả chuỗi.</p>']
    for row in count:
        headings.append(f'<h2>{row["scene"]} · F{row["frame"]} · {row["arm"]}</h2><p>IoU với mục tiêu {row["predicted_iou"]:.3f}, với đối thủ {row["rival_iou"]:.3f}.</p><img src="local-only/{row["file"]}" alt="LiDAR và sáu camera">')
    page.write_text("\n".join(headings)+"\n")
if __name__=="__main__":
    main()
