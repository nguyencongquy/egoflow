"""Recompute paired confidence intervals treating shared driving logs as one cluster."""
from pathlib import Path
import argparse
import json

import pandas as pd

from common import ROOT
from summarize import cluster_ci, pair_summary

parser=argparse.ArgumentParser()
parser.add_argument("--out",type=Path,default=ROOT/"results")
parser.add_argument("--exposure",type=Path,default=ROOT/"results/exposure.json")
args=parser.parse_args()
logs=json.loads(args.exposure.read_text())["mini_log_groups"]
rows=pd.read_csv(args.out/"paired-frames.csv.gz",low_memory=False)
rows=rows[rows.scope.eq("mini")].copy()
rows["log_id"]=rows.scene.map(logs)
assert rows.log_id.notna().all()
records=[]
for (condition,task,variant), group in rows.groupby(["condition","task","variant"]):
    one=group.drop(columns="scene").rename(columns={"log_id":"scene"})
    lo,hi=cluster_ci(one)
    records.append(dict(condition=condition,task=task,variant=variant,n=len(group),
                        logs=one.scene.nunique(),delta=one.delta.mean(),ci_lo=lo,ci_hi=hi))
pd.DataFrame(records).to_csv(args.out/"log-cluster-sensitivity.tsv",sep="\t",index=False)
