from io_data import load, dump
import csv
from collections import Counter
import numpy as np

A = load("../bench_yaw/checked.json")
B = load("checked.json") + load("seq_view.json")


def key(d):
    m = d["task"]
    return (
        d["case"],
        "Studio" if m in ("History", "Sequential") else m.removeprefix("T"),
        d["left"],
        d["right"],
        d["frame"],
    )


base = {key(d): d for d in A}
assert len(base) == len(A) == 1336
pairs = []
for d in B:
    a = base[key(d)]
    assert d["qc_n"] == a["qc_n"] and d["state"] == a["state"]
    p = {
        k: d[k]
        for k in ["case", "task", "left", "right", "frame", "step", "state", "qc_n"]
    }
    for m in [
        "mode",
        "strict",
        "pass_both",
        "xyz",
        "yaw",
        "iou",
        "recall",
        "slack",
        "near_ground",
        "neighbors",
        "shared",
        "bottom",
        "miss",
    ]:
        p[m + "_A"] = a[m]
        p[m + "_B"] = d.get(m)
    pairs.append(p)


def save(name, rows):
    with open(name + ".csv", "w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


save("pairs", pairs)


def delta(r):
    res = dict(
        n=len(r),
        gained=sum(d["pass_both_B"] > d["pass_both_A"] for d in r),
        lost=sum(d["pass_both_B"] < d["pass_both_A"] for d in r),
    )
    for t in ["A", "B"]:
        for m in [
            "strict",
            "pass_both",
            "xyz",
            "yaw",
            "recall",
            "iou",
            "near_ground",
            "neighbors",
        ]:
            v = [d[m + "_" + t] for d in r]
            res[m + "_" + t] = (
                sum(v)
                if m in ["strict", "pass_both"]
                else sum(q > 0 for q in v)
                if m in ["near_ground", "neighbors"]
                else round(float(np.mean(v)), 5)
            )
    return res


stats = []
for m in sorted({p["task"] for p in pairs}):
    z = [d for d in B if d["task"] == m]
    assert {key(d) for d in z} == {k for k in base if k[1] == key(z[0])[1]}
    for k in ["ALL"] + [f"{j:02d}" for j in range(1, 9)]:
        rows = [
            p
            for p in pairs
            if (k == "ALL" or p["case"] == k)
            and p["task"] == m
            and p["strict_A"] != None
        ]
        if rows:
            stats.append(dict(task=m, case=k, **delta(rows)))
save("ab", stats)
print(*[x for x in stats if x["case"] == "ALL"], sep="\n")
