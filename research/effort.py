"""Independent audit layer for semantic event logs. Stdlib only."""
import argparse,csv,json,math,random,statistics
from collections import Counter, defaultdict
from pathlib import Path

EDIT={"draw","translate","resize","rotate","numeric_edit","class_edit","visibility_edit","lifecycle_edit","correction"}
ACTIONS=EDIT|{"confirm","jump","select","play","pause","camera_expand","camera_zoom","camera_pan",
              "camera_inspect","qc_ack","qc_resolve","jump_issue","save","export","submit","undo","redo",
              "cancel","reject_suggestion","claim","next_anchor_start","set_view"}
CONTROL={"start","accepted","fail","timeout","abandon","wait","unrelated","review_queue","reviewer_work","auto_generation"}
SOURCES={"scripted","simulated","archived","measured_human"}
META=("session_id","operator_code","experience_band","tool_build","task_id","order","source_kind","tool","mode",
      "package_sha256","seed_sha256")
FIELDS=META+("event_id","monotonic_ms","action","track_alias","frame","gesture_id","origin","changed_fields",
             "linked_issue","wait_ms","outcome")

def load_jsonl(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]

def union(intervals):
    merged=[]
    for start,end in sorted(intervals):
        if merged and merged[-1][1]>=start:
            merged[-1][1]=max(end,merged[-1][1])
        else:
            merged.append([start,end])
    return merged

def span(v): return sum(b-a for a,b in union(v))

def intersect(a,b):
    return [(max(i,k),min(j,l)) for i,j in a for k,l in b if min(j,l)>max(i,k)]

def session(events,timeout_ms):
    if not events: raise ValueError("Empty session")
    meta={k:str(events[0].get(k,"")) for k in META}
    if any(not x for x in meta.values()) or meta["source_kind"] not in SOURCES:
        raise ValueError("Missing or invalid metadata")
    by_id={}
    for e in events:
        if {k:str(e.get(k,"")) for k in META}!=meta: raise ValueError("Session metadata changed")
        key=str(e["event_id"]); ts=float(e["monotonic_ms"])
        if not key or not math.isfinite(ts) or ts<0: raise ValueError("Invalid event ID or time")
        if e["action"] not in ACTIONS|CONTROL: raise ValueError(f"Unknown action {e['action']}")
        if key in by_id:
            previous=by_id[key]
            if any(previous.get(k)!=e.get(k) for k in ("action","track_alias","frame","gesture_id","outcome")):
                raise ValueError("Conflicting event ID")
            continue
        by_id[key]=e
    events=sorted(by_id.values(),key=lambda e:float(e["monotonic_ms"]))
    starts=[float(e["monotonic_ms"]) for e in events if e["action"]=="start"]
    exits=[e for e in events if e["action"] in ("accepted","fail","timeout","abandon")]
    if len(starts)!=1 or len(exits)!=1: raise ValueError("Exactly one start and final disposition required")
    begin=starts[0]; end=float(exits[0]["monotonic_ms"])
    if end<begin or any(float(e["monotonic_ms"])<begin or float(e["monotonic_ms"])>end for e in events):
        raise ValueError("Events outside task window")
    if exits[0]["action"]=="accepted" and not any(e["action"]=="export" for e in events):
        raise ValueError("Acceptance requires an export")
    intervals=defaultdict(list)
    actions=Counter(); gestures={}; edited=set(); corrections=set(); edit_after=set()
    first_submission=None
    second_confirmation=None
    confirmations=set()
    for e in events:
        a=e["action"]; ts=float(e["monotonic_ms"]); wait=float(e.get("wait_ms") or 0)
        if not math.isfinite(wait) or wait<0 or ts+wait>end: raise ValueError("Invalid interval")
        if a in {"reviewer_work","review_queue","unrelated","wait"}:
            intervals[a].append((ts,ts+wait))
        if a=="submit" and first_submission is None: first_submission=ts
        if a not in ACTIONS:
            continue
        gesture=e.get("gesture_id") or e["event_id"]
        pair=(e.get("track_alias"),e.get("frame"))
        if gesture in gestures:
            prior_event=gestures[gesture]
            if prior_event.get("frame")!=e.get("frame") or prior_event.get("track_alias")!=e.get("track_alias"):
                raise ValueError("Gesture reused across target/frame")
            # Some platforms echo one geometry gesture as a confirmation. Preserve its state count.
        else:
            gestures[gesture]=e
            actions[a]+=1
        if a in EDIT and all(x not in ("",None) for x in pair) and e.get("outcome")!="canceled":
            edited.add(pair)
            if a=="correction" or e.get("origin") in ("rework","correction"):
                corrections.add(gesture)
            if first_submission is not None: edit_after.add(gesture)
        if a=="confirm" and e.get("outcome") not in ("canceled","rejected"):
            confirmations.add(gesture)
            if len(confirmations)==2 and second_confirmation is None: second_confirmation=ts
    exclude=union(intervals["unrelated"]+intervals["review_queue"])
    raw=end-begin
    comparable=raw-span(exclude)
    comparable_accepted=exits[0]["action"]=="accepted" and comparable<=timeout_ms
    waits=span(intervals["wait"])-span(intersect(union(intervals["wait"]),exclude))
    reviewer=span(intervals["reviewer_work"])-span(intersect(union(intervals["reviewer_work"]),exclude))
    occupied=span(intervals["wait"]+intervals["reviewer_work"])-span(intersect(union(intervals["wait"]+intervals["reviewer_work"]),exclude))
    return meta|dict(source_valid=True,outcome=exits[0]["action"],accepted=comparable_accepted,
          manual_actions=sum(actions.values()),editing_actions=sum(actions[a] for a in EDIT),
          confirmed_events=len(confirmations),edited_track_frames=len(edited),correction_gestures=len(corrections),
          rework_gestures=len(edit_after),retained_keyframes=None,actions=dict(actions),
          elapsed_s=raw/1000,comparable_s=comparable/1000,active_operator_s=(comparable-occupied)/1000,
          system_wait_s=waits/1000,reviewer_labor_s=reviewer/1000,excluded_s=span(exclude)/1000,
          first_submission_s=None if first_submission is None else (first_submission-begin)/1000,
          second_anchor_s=None if second_confirmation is None else (second_confirmation-begin)/1000,
          capped_to_acceptance_s=min(comparable,timeout_ms)/1000 if comparable_accepted else timeout_ms/1000,
          is_measured_human_time=meta["source_kind"]=="measured_human",human_superiority_claim_allowed=False,
          dedup_events=len(events),dedup_gestures=len(gestures))

def balanced(rows,k):
    """Equal weight per matched task × experience, separately within arm."""
    tables=defaultdict(lambda:defaultdict(list))
    for r in rows:
        if r.get(k) is not None:
            tables[r["mode"],r["task_id"],r["experience_band"]][r["tool"]].append(r[k])
    modes=defaultdict(list)
    for (mode,task,band),grp in tables.items():
        if set(grp)=={"EgoFlow","CVAT"}:
            modes[mode].append(dict(task=task,band=band,EgoFlow=statistics.mean(grp["EgoFlow"]),CVAT=statistics.mean(grp["CVAT"])))
    output={}
    for mode,data in modes.items():
        mean=lambda tool:statistics.mean(x[tool] for x in data)
        a,b=mean("EgoFlow"),mean("CVAT")
        output[mode]=dict(blocks=len(data),EgoFlow=a,CVAT=b,absolute=b-a,percent=100*(b-a)/b if b else None,pairs=data)
    return output

def analyze(events, quality, assignments, parity, timeout_ms=900000):
    raw=defaultdict(list)
    for e in events: raw[e["session_id"]].append(e)
    result=[];invalid=[]
    for key,v in sorted(raw.items()):
        try: result.append(session(v,timeout_ms))
        except (ValueError,TypeError,KeyError) as err: invalid.append(dict(session_id=key,error=str(err)))
    q={r["session_id"]:r for r in quality}
    if len(q)!=len(quality): invalid.append(dict(error="Duplicate quality rows"))
    expected={r["session_id"]:r for r in assignments}
    if len(expected)!=len(assignments): invalid.append(dict(error="Duplicate assignment IDs"))
    pairs=defaultdict(list)
    for r in result:
        p=q.get(r["session_id"],{})
        r["quality"]=p
        r["retained_keyframes"]=p.get("retained_keyframes")
        r["common_acceptance"]=bool(r["accepted"] and p.get("acceptance_met") is True
            and p.get("blinded_review") is True and all(p.get(k)==0 for k in ("missing","duplicate","outside","id_switches","wrong_class","fragmentation"))
            and p.get("required",0)>0 and p.get("strict_count")==p.get("required"))
        if not r["common_acceptance"]:
            r["capped_to_acceptance_s"]=timeout_ms/1000
        if r["session_id"] in expected:
            for k in ("operator_code","experience_band","tool","mode","task_id","order"):
                if r[k]!=expected[r["session_id"]][k]: invalid.append(dict(session_id=r["session_id"],error="Assignment mismatch "+k))
            for k in ("package_sha256","seed_sha256"):
                if expected[r["session_id"]].get(k) and r[k]!=expected[r["session_id"]][k]:
                    invalid.append(dict(session_id=r["session_id"],error="Frozen input mismatch "+k))
        pairs[r["mode"],r["task_id"]].append(r)
    missing=sorted(set(expected)-{r["session_id"] for r in result})
    parity_hashes=all(len({(x["package_sha256"],x["seed_sha256"]) for x in rr})==1 for rr in pairs.values())
    complete=bool(expected) and not missing and len(result)==len(expected)
    genuine=bool(result) and all(r["is_measured_human_time"] for r in result)
    parity_keys=("verified","camera_parity","sensor_parity","clock_parity","export_roundtrip","same_visible_tools","mvp_passed")
    actual_parity=all(parity.get(k) is True for k in parity_keys) and parity.get("native_cvat_3d_track") is True
    valid=complete and genuine and parity_hashes and actual_parity and not invalid and all(r["common_acceptance"] for r in result)
    metrics={}
    for key in ("manual_actions","editing_actions","confirmed_events","retained_keyframes","correction_gestures",
                "capped_to_acceptance_s","elapsed_s","system_wait_s","reviewer_labor_s"):
        metrics[key]=balanced(result,key)
    accepted={k:balanced([r for r in result if r["common_acceptance"]],k)
              for k in ("manual_actions","comparable_s","editing_actions")}
    quality_by_tool={tool:dict(assigned=sum(x.get("tool")==tool for x in assignments),
           observed=sum(x["tool"]==tool for x in result),accepted=sum(x["tool"]==tool and x["common_acceptance"] for x in result))
           for tool in ("EgoFlow","CVAT")}
    # Pilot models variance. Formal superiority requires a separately sized evaluation plan and CI.
    return dict(attempts=result,invalid=invalid,missing_assignments=missing,parity_verified=actual_parity,
        identical_inputs_within_task=parity_hashes,feasible_matched_human_analysis=valid,human_superiority_claim_allowed=False,
        is_measured_human_time=genuine,completion=quality_by_tool,balanced_all=metrics,accepted_only_diagnostic=accepted,
        claim_reason="pilot only" if valid else "missing matched human/equal-quality/parity evidence")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--events",required=True,type=Path);p.add_argument("--quality",required=True,type=Path)
    p.add_argument("--assignments",required=True,type=Path);p.add_argument("--parity",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path);p.add_argument("--timeout-ms",type=float,default=900000)
    a=p.parse_args()
    with a.assignments.open() as f:
        ass=list(csv.DictReader(f))
    report=analyze(load_jsonl(a.events),load_jsonl(a.quality),ass,json.loads(a.parity.read_text()),a.timeout_ms)
    a.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")

if __name__=="__main__": main()
