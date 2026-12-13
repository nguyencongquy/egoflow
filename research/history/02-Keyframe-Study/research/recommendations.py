"""Consolidate advice without reference geometry or retrospective outcome labels."""
import argparse
import json
import gzip
from pathlib import Path
from io_data import ROOT

def merge(out):
    with (out/"recommendations.jsonl").open("w") as dst, gzip.open(out/"recommendations.jsonl.gz","wt",compresslevel=5) as compressed:
        for fname in ("recommendations-B.jsonl","recommendations-review.jsonl"):
            for line in (out/fname).open():
                row=json.loads(line)
                pre=row["stage"]=="before_right_anchor"
                row["status"]="inspection_only"
                row["method_used"]=None if pre else row["method"]
                if pre:
                    row["method_requested"]="Auto"
                    row["anchor_motion_known"]=len(row["known_anchors"])>1
                row["provenance_scope"]="offline_sensor_data_between_confirmed_anchors" if not pre else "history_only_clock"
                output=json.dumps(row,separators=(",",":"))+"\n"
                dst.write(output)
                compressed.write(output)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    merge(p.parse_args().out)
