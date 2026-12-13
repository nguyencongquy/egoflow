"""Known-totals fixtures for the legacy and independent effort parsers."""
import csv,json
from pathlib import Path
from effort import analyze, FIELDS
from n1_02b.equal_budget_and_cvat import (
    BudgetRunRecord, EqualBudgetRecorder, generate_latin_square_assignments,
    export_identical_prelabel_package,parse_and_validate_timing_logs)

ROOT=Path(__file__).resolve().parents[1]
MOCK=ROOT/"test"/"mock"

def js(path,value): path.write_text(json.dumps(value,indent=2)+"\n")
def jl(path,rows): path.write_text("".join(json.dumps(r)+"\n" for r in rows))
def fixture():
    MOCK.mkdir(exist_ok=True)
    assignments=[]
    events=[]
    quality=[]
    for tool,key in (("EgoFlow","E"),("CVAT","C")):
        ass=dict(session_id="script-"+key,operator_code="MOCK-"+key,experience_band="fixture",tool=tool,
                 mode="blank",task_id="mock-task",order="AB" if key=="E" else "BA")
        assignments.append(ass)
        data=[(0,"start","start"),(500,"draw","g1"),(750,"confirm","g1"),(1100,"jump","g2"),
              (1400,"camera_inspect","g3"),(1900,"numeric_edit","g4"),(2200,"confirm","g5"),
              (3000,"submit","g6"),(3500,"wait","w1"),(3800,"wait","w2"),(3700,"review_queue","r1"),
              (4700,"reviewer_work","r2"),(5500,"correction","g7"),(6200,"export","g8"),
              (7000,"accepted" if key=="E" else "timeout","end")]
        for i,(at,action,gesture) in enumerate(data):
            row=dict(ass,tool_build="mock-only",source_kind="scripted",package_sha256="fixture-data-hash",seed_sha256="fixture-blank",
                event_id=f"{key}-{i}",monotonic_ms=at,action=action,track_alias="A",
                frame=0 if i<=2 else 4,gesture_id=gesture,origin="rework" if action=="correction" else "operator",
                changed_fields="",linked_issue="",outcome="ok",wait_ms={8:800,9:900,10:300,11:300}.get(i,0))
            events.append(row)
            if action=="jump": events.append(dict(row)) # same semantic echo
        quality.append(dict(session_id=ass["session_id"],required=9,strict_count=9 if key=="E" else 8,
            missing=0 if key=="E" else 1,duplicate=0,outside=0,id_switches=0,fragmentation=0,wrong_class=0,
            retained_keyframes=2,blinded_review=True,acceptance_met=key=="E"))
    jl(MOCK/"events.jsonl",events);jl(MOCK/"quality.jsonl",quality)
    with (MOCK/"assignments.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(assignments[0]));w.writeheader();w.writerows(assignments)
    summary=analyze(events,quality,assignments,{},timeout_ms=10000)
    assert summary["completion"]["EgoFlow"]["accepted"]==1
    assert summary["completion"]["CVAT"]["accepted"]==0
    assert all(r["manual_actions"]==8 and r["confirmed_events"]==2 and r["editing_actions"]==3
        and r["system_wait_s"]==.9 and r["reviewer_labor_s"]==.3 for r in summary["attempts"])
    assert all(r["human_superiority_claim_allowed"] is False for r in summary["attempts"])
    js(ROOT/"results/dry-run.json",summary)

def legacy():
    base=dict(scene_name="s",prelabel_sha256="same_empty_seed",active_wall_time_s=10,manual_anchors=2,
              corrections=1,accepted_drafts=1,is_measured_human_time=True,recall_at_095=.95,round_index=1)
    eligible=[dict(base,operator_id=o,tool=t) for o in ("mock-A","mock-B") for t in ("studio_3d","cvat_3d")]
    groups={
        "empty":[],
        "incomplete_pairs":[x for x in eligible if x["operator_id"]=="mock-A" or x["tool"]=="studio_3d"],
        "all_round_one_same_order":eligible,
        "duplicate_round":eligible+[eligible[0]],
        "empty_seed_different_data":[dict(x,package_sha256=x["tool"]) for x in eligible],
        "slower_studio":[dict(x,active_wall_time_s=(14 if x["tool"]=="studio_3d" else 10)) for x in eligible],
        "missing_identity_and_completeness":eligible,
        "scripted":[dict(x,is_measured_human_time=False) for x in eligible],
    }
    audit={}
    for label,group in groups.items():
        output=parse_and_validate_timing_logs(group)
        # Mock rows may mimic human schema to probe the legacy gate. Never report them as human.
        audit[label]=dict(legacy_claim_flag=output["human_superiority_claim_allowed"],
            parser_report=output["claim_status"],mean_delta_s=(output["paired_summary"] or {}).get("mean_paired_delta_studio_minus_cvat_s"),
            source_kind="scripted",is_measured_human_time=False,human_superiority_claim_allowed=False)
    r=EqualBudgetRecorder(hardware_spec={"fixture":True})
    rec=r.record_run(workflow_name="fixture",split_name="mock",scene_names=["test"],anchors_per_track_counts=[2],
        corrections=1,accepted_drafts=0,whole_scene_recall_at_095=None,whole_scene_precision_at_095=None,
        interior_only_recall_at_095=None,gaps_s=[2],unit_latencies_ms=[8])
    assert isinstance(rec,BudgetRunRecord) and rec.total_human_box_inputs==3
    order=generate_latin_square_assignments(["p1","p2"],["a","b"])
    assert order["balanced_order"] and order["balanced_scenes"]
    frames=[dict(frame_index=0,sample_token="t",timestamp_us=1)]
    src=dict(frame_index=0,track_id="A",native_category="vehicle.car",center_xyz=[0,0,1],size_wlh=[2,4,1.5],rotation_wxyz=[1,0,0,0])
    package=export_identical_prelabel_package(scene_name="mock",scene_token="id",frames=frames,boxes=[src],
          out_dir=MOCK/"prelabels",model_id="none")
    js(ROOT/"results/legacy-audit.json",dict(cases=audit,budget_record=rec.to_dict(),latin_square=order,
       prelabel=package))

if __name__=="__main__":
    fixture()
    legacy()
