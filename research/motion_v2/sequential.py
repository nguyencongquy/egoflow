from io_data import *
from assistant3d import scan
from motion import advance
from collections import defaultdict
import csv

ds = mini()
meta = load("../yaw_qc/roster.json")
lab = load("../yaw_qc/labels.json")


def getbox(k, i, stress):
    b = lab[k][str(i)]
    v = tuple(tuple(b[t]) for t in ("center_xyz", "size_wlh", "rotation_wxyz"))
    return noise(v, meta[int(k) - 1]["track"], i) if stress else v


def seq(stress):
    data = load("stress_runs.json" if stress else "runs.json")
    store = {}
    pred = []
    for x in data:
        if x["task"] != "TStudio":
            continue
        k, l, r, i = x["case"], x["left"], x["right"], x["frame"]
        c = meta[int(k) - 1]
        fr = ds[c["scene"]]["frames"]
        ts = lambda j: fr[j]["ts"] / 1e6
        if (k, l, r) not in store:
            store[k, l, r] = [(l, getbox(k, l, stress)), (r, getbox(k, r, stress))]
        history = store[k, l, r]
        assert history[-1][0] == i - 1
        if i == r + 1 or history[-1][1] is None or history[-2][1] is None:
            b = x["box"]
            mode = x["mode"]
        else:
            (j, old), (z, last) = history[-2:]
            f = fr[i]
            p, tree = scan(
                str(DATA / f["path"]),
                tuple(
                    (tuple(f[t]["rotation"]), tuple(f[t]["translation"]))
                    for t in ["calib", "ego"]
                ),
            )
            cloud = p[sorted(tree.query_ball_point(last[0][:2], 19))]
            b, mode = advance(old, last, ts(z) - ts(j), ts(i) - ts(z), c["cat"], cloud)
            if mode != "scan":
                b = x["box"]
                mode = x["mode"]
        history.append((i, b if mode == "scan" else None))
        pred.append(dict(case=k, left=l, right=r, frame=i, box=b, mode=mode))
    return pred


dump("seq_clean.json", seq(False))
dump("seq_noise.json", seq(True))
