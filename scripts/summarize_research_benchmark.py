"""Group frozen per-frame scores without dropping missing values or abstentions."""
from collections import defaultdict
import csv
import gzip
from pathlib import Path
import statistics
import sys

THRESHOLDS = (0.50, 0.70, 0.80, 0.90, 0.95)
BASE = ("variant","protocol","condition","requested")
OUTPUTS = {
    "before_after": BASE,
    "interpolation_gap": (*BASE,"gap"),
    "forward_horizon": (*BASE,"horizon"),
    "per_class": (*BASE,"category"),
    "per_scenario": (*BASE,"motion"),
    "per_visibility": (*BASE,"visibility"),
}

class Group:
    def __init__(self):
        self.iou = []
        self.bev = []
        self.xyz = []
        self.yaw = []
        self.size = []
        self.counts = defaultdict(int)
        self.windows = {}
        self.latency = {}

    def add(self,r):
        status = r["status"]
        self.counts[status] += 1
        window = r["window_id"]
        self.latency[window] = float(r["segment_latency_ms"])
        eligible, predicted, minimum = self.windows.get(window, (0, 0, 1))
        if status != "missing_reference":
            eligible += 1
        if status == "scored":
            iou = float(r["iou_3d"])
            predicted += 1
            minimum = min(minimum, iou)
            for key, values in (("iou_3d",self.iou),("iou_bev",self.bev),("xyz_m",self.xyz),
                                ("yaw_deg",self.yaw),("wlh_l1_m",self.size)):
                values.append(float(r[key]))
        self.windows[window] = (eligible,predicted,minimum)

    def result(self):
        scored = len(self.iou)
        refs = sum(self.counts.values()) - self.counts["missing_reference"]
        eligible_segments = sum(eligible>0 for eligible,predicted,minimum in self.windows.values())
        complete = sum(eligible and eligible==predicted and minimum>=.95
                       for eligible,predicted,minimum in self.windows.values())
        stat = lambda arr: statistics.median(arr) if arr else None
        latency = sorted(self.latency.values())
        return {
            "references":refs, "scored":scored, "coverage":scored/refs if refs else None,
            "missing_reference":self.counts["missing_reference"],"missing_prediction":self.counts["missing_prediction"],
            "abstained":self.counts["abstained_after_stop"],
            "abstention_rate":self.counts["abstained_after_stop"]/refs if refs else None,
            "segments_with_ref":eligible_segments, "whole_segment_pass_095":complete,
            "whole_segment_pass_095_rate":complete/eligible_segments if eligible_segments else None,
            "worst_iou_3d":min(self.iou,default=None),"median_iou_3d":stat(self.iou),
            "median_bev_iou":stat(self.bev),"median_center_m":stat(self.xyz),
            "median_yaw_deg":stat(self.yaw),"median_dim_l1_m":stat(self.size),
            "latency_p50_ms":stat(latency),
            "latency_p95_ms":latency[math.ceil(len(latency)*.95)-1] if latency else None,
            **{f"pass_iou_{t:.2f}":sum(i>=t for i in self.iou) for t in THRESHOLDS},
            **{f"pass_rate_all_references_{t:.2f}":sum(i>=t for i in self.iou)/refs if refs else None for t in THRESHOLDS},
        }

import math

def main(folder):
    groups = {k:defaultdict(Group) for k in OUTPUTS}
    files = [folder / f"{name}-per-frame.csv.gz" for name in ("baseline","research","integrated")]
    for path in files:
        with gzip.open(path,"rt") as f:
            for r in csv.DictReader(f):
                for name,keys in OUTPUTS.items():
                    if name=="interpolation_gap" and r["protocol"]!="interpolation":
                        continue
                    if name=="forward_horizon" and r["protocol"]!="forward":
                        continue
                    groups[name][tuple(r[k] for k in keys)].add(r)
    for name,metrics in groups.items():
        with (folder/f"{name}.csv").open("w",newline="") as f:
            fields = [*OUTPUTS[name],*next(iter(metrics.values())).result()]
            wr=csv.DictWriter(f,fieldnames=fields)
            wr.writeheader()
            for values,metric in sorted(metrics.items()):
                wr.writerow({**dict(zip(OUTPUTS[name],values)),**metric.result()})

if __name__ == "__main__":
    main(Path(sys.argv[1]))
