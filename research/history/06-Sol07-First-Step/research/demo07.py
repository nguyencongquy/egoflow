"""Build an offline viewer from sealed scored records."""
import json
from collections import defaultdict
from archive06 import records
from io_data import ROOT, load

def main():
    results=ROOT/"results"
    groups={}
    wanted={}
    roll={v["id"]:v for v in load(results/"roll-requests.json")}
    intervals={v["id"]:v for v in load(results/"intervals-requests.json")}
    for row in load(results/"contact-index.json"):
        if row["case"].startswith("sweep_rescue"):
            key=row["id"]
            for mode,arms in (("P",("hold","heading")),("T",("hold","T2","B1","T20","T20-time"))):
                name=f'{mode} · {row["scene"]} · F{row["a"]}'
                groups[name]=dict(anchor=list(roll[key]["anchors"].values()),arms=defaultdict(list))
                wanted.update({("roll",key,a):name for a in arms})
    for ep in load(results/"intervals-episodes.json"):
        if ep.get("tag") in ("case-03","case-04"):
            key=ep["id"]
            name=f'I · {ep["tag"]}'
            groups.setdefault(name,dict(anchor=list(intervals[key]["anchors"].values()),arms=defaultdict(list)))
            wanted["intervals",key,ep["arm"]]=name
    for section in ("roll","intervals"):
        for row in records(results/f"{section}-scores.jsonl.gz"):
            name=wanted.get((section,row["id"],row["arm"]))
            if name:
                groups[name]["arms"][row["arm"]].append({k:row[k] for k in (
                    "frame","offset","geometry","ref","ok","iou","xy","yaw","state","rival")})
    template=(ROOT/"research/viewer07.template.html").read_text()
    (ROOT/"DEMO_VI.html").write_text(template.replace("/* PAYLOAD */",json.dumps(groups,ensure_ascii=False,separators=(",",":"))))

if __name__=="__main__":
    main()
