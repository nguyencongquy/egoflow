"""Quality on normalized global cuboids with a stable reviewer mapping."""
import argparse,json,math
from collections import defaultdict,Counter
from pathlib import Path
from n1_02b.independent_scorer import score_box_pair

def quality(reference,predictions,mapping,blinded):
    if len(set(mapping.values()))!=len(mapping):
        raise ValueError("Stable mapping must be one-to-one")
    by=defaultdict(list); outside=wrong=unknown=0
    for p in predictions:
        if p.get("source")=="preview":
            outside+=1;continue
        frame=str(p["frame"]); alias=mapping.get(p["track_id"])
        if alias is None:
            unknown+=1;continue
        if alias not in reference.get(frame,{}):
            outside+=1;continue
        by[frame,alias].append(p)
    details=[]
    for f,aliases in reference.items():
        for a,g in aliases.items():
            matches=by[f,a]
            if len(matches)!=1: continue
            p=matches[0]
            if p["class"]!=g["class"]:
                wrong+=1
                continue
            score=score_box_pair(p,g)
            details.append(dict(frame=f,alias=a,strict=score.pass_c10_strict,iou_095=score.pass_iou_095_gte,
                iou=score.iou_3d,xyz=score.xyz_err_m,yaw=score.yaw_err_deg,bev=score.bev_iou))
    required=sum(len(v) for v in reference.values())
    missing=sum(not by[f,a] for f,ref in reference.items() for a in ref)
    duplicate=sum(max(0,len(v)-1) for v in by.values())
    passes=sum(d["strict"] for d in details)
    return dict(required=required,strict_count=passes,missing=missing,duplicate=duplicate,outside=outside,
        unknown_tracks=unknown,wrong_class=wrong,recall_at_095=(sum(d["iou_095"] for d in details)/required if required else None),
        retained_keyframes=sum(p.get("source")=="keyframe" for p in predictions),
        blinded_review=blinded,geometry_acceptance=bool(required and passes==required and missing+duplicate+outside+wrong+unknown==0),
        frames=details)

def main():
    p=argparse.ArgumentParser();p.add_argument("reviewer_reference",type=Path);p.add_argument("submission",type=Path);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();ref=json.loads(a.reviewer_reference.read_text());s=json.loads(a.submission.read_text())
    r=quality(ref[s["task_id"]]["frames"],s["boxes"],s["stable_mapping"],s.get("blinded_review") is True)
    r.update(session_id=s["session_id"],id_switches=s.get("reviewed_id_switches"),fragmentation=s.get("reviewed_fragmentation"))
    r["acceptance_met"]=r["geometry_acceptance"] and r["blinded_review"] and r["id_switches"]==r["fragmentation"]==0
    a.out.write_text(json.dumps(r,ensure_ascii=False)+"\n")
if __name__=="__main__": main()
