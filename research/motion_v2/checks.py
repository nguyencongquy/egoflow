from io_data import *
from assistant3d import *
from plane import floor, cases as plane_cases

plane_cases[:] = load("../yaw_qc/roster.json")
from raw import boxes
from collections import defaultdict
import csv

ds = mini()
C = {c["id"]: c for c in load("../yaw_qc/roster.json")}
D = load("runs.json")
cl = load("cloud.json")
from functools import lru_cache


@lru_cache(None)
def raw(k, i):
    c = C[k]
    sc = ds[c["scene"]]
    f = sc["frames"][i]
    p = np.fromfile(DATA / f["path"], np.float32).reshape(-1, 5)[:, :3].astype(float)
    for name in ["calib", "ego"]:
        p = mul(p, rot(f[name]["rotation"]).T) + f[name]["translation"]
    b = cl[k + "-" + str(i)]["g"]
    if b is None:
        return p, None, None
    qc = (abs(mul(p - b[0], rot(b[2]))) <= half(b) + 1e-7).all(1)
    g = (
        sc["truth"][c["track"]][i][0]
        if k == "06"
        else [boxes[k][str(i)][z] for z in ["center_xyz", "size_wlh", "rotation_wxyz"]]
    )
    u, n, cond = floor(k, i, g, half(g))
    v = mul(p - g[0], rot(g[2]))
    road = (abs(v[:, 0] * u[0] + v[:, 1] * u[1] + u[2] - v[:, 2]) <= 0.08) & (
        abs(v[:, :2]) < half(g)[:2] + 2
    ).all(1)
    return p, qc, road


for d in D:
    k = d["case"]
    i = d["frame"]
    b = d["box"]
    p, qc, road = raw(k, i)
    lo = mul(p - b[0], rot(b[2]))
    mask = (abs(lo) <= half(b) + 1e-7).all(1)
    assert mask.sum() == d["n"]
    d["near_ground"] = None
    d["overhang"] = None
    d["miss"] = None
    if qc is None:
        continue
    assert (mask & qc).sum() == d["shared"] and qc.sum() == d["qc_n"]
    d["near_ground"] = int(sum(road & mask))
    d["overhang"] = float(
        max(0, max(np.r_[half(b) - lo[qc].max(0), half(b) + lo[qc].min(0)]))
    )
    d["tight"] *= int(d["near_ground"] == 0)
    d["pass_both"] = d["strict"] * d["tight"]
    d["miss"] = float(max(0, np.max(abs(lo[qc]) - half(b))))
dump("checked.json", D)


def save(name, A):
    with open(name + ".csv", "w") as f:
        w = csv.DictWriter(f, fieldnames=list(A[0]))
        w.writeheader()
        for d in A:
            w.writerow({**d, **({"box": json.dumps(d["box"])} if "box" in d else {})})


save("frames", D)


def summary(R):
    a = [d for d in R if d["strict"] is not None]

    def avg(key):
        return round(float(np.mean([x[key] for x in a])), 4) if a else None

    return dict(
        N=len(a),
        unscored=len(R) - len(a),
        strict=sum(x["strict"] for x in a),
        tight=sum(x["tight"] for x in a),
        both=sum(x["pass_both"] for x in a),
        recall=avg("recall"),
        iou=avg("iou"),
        xyz=avg("xyz"),
        yaw=avg("yaw"),
        ground=sum(x["near_ground"] > 0 for x in a),
        neighbor=sum(x["neighbors"] > 0 for x in a),
        empty=sum(x["shared"] == 0 for x in a),
        all_points=sum(x["recall"] == 1 for x in a),
    )


S = []
for mode in ["I", "Studio", "Hold", "CV", "TStudio", "THold", "TCV", "History"]:
    for k in ["ALL"] + list(C):
        R = [d for d in D if d["task"] == mode and (k == "ALL" or k == d["case"])]
        S.append(dict(case=k, task=mode, **summary(R)))
        if k == "ALL":
            print(S[-1])
            for p, t in [(0.8, 0.2), (0.9, 0.1), (1, 0.1)]:
                print(
                    p,
                    t,
                    sum(
                        d["strict"]
                        and d["recall"] >= p
                        and d["purity"] >= p
                        and d["slack"] != None
                        and d["slack"] <= t
                        and not d["neighbors"]
                        for d in R
                        if d["strict"] != None
                    ),
                )
save("summary", S)
save(
    "horizons",
    [
        dict(
            task=m,
            horizon=i,
            **summary([x for x in D if x["task"] == m and x["step"] == i]),
        )
        for m in ["Hold", "CV", "Studio", "History", "TStudio", "TCV", "THold"]
        for i in sorted({x["step"] for x in D if x["task"] == m})
    ],
)
groups = defaultdict(list)
for x in D:
    if x["task"] in ["I", "Gap", "Studio", "History", "TStudio"]:
        groups[x["task"], x["case"], x["left"], x["right"]].append(x)
G = [
    dict(
        task=m,
        case=k,
        left=l,
        right=r,
        complete=int(all(x["pass_both"] for x in a)),
        **summary(a),
    )
    for (m, k, l, r), a in groups.items()
]
save("segments", G)
for k in C:
    best = max(
        [
            (x["right"] - x["left"], x["left"], x["right"])
            for x in G
            if x["case"] == k and x["task"] in ["I", "Gap"] and x["complete"]
        ],
        default=None,
    )
    print(k, best)
print(
    "passing with floor",
    [
        (x["task"], x["case"], x["frame"])
        for x in D
        if x["pass_both"] and x["near_ground"]
    ],
)
