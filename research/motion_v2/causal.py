"""Reconstruct every forward proposal with at most two labels and timestamp-limited scan access."""

from io_data import mini, load, DATA, geometry
from assistant3d import scan
from geometry import predict
import motion as alg
from collections import Counter
import numpy as np

cases = {c["id"]: c for c in load("../yaw_qc/roster.json")}
labels = load("../yaw_qc/labels.json")
ds = mini()


def test(c, left, right, i, mode, inputs, ts, points):
    a, b = inputs
    dt = ts[right] - ts[left]
    t = ts[i] - ts[right]
    if mode == "I":
        tmp = {
            "token": "offline",
            "frames": [
                {"sample": str(j), "ts": round(v * 1e6)} for j, v in enumerate(ts)
            ],
        }
        z = geometry(predict(tmp, "target", c, left, right, a, b)[0][i - left - 1])
        return alg.refine(z, points(i, z, False), c)[0]
    if mode in ("Hold", "THold"):
        out = b
    elif mode == "History":
        recent = None
        if right - left > 1:
            tmp = {
                "token": "offline",
                "frames": [
                    {"sample": str(j), "ts": round(v * 1e6)}
                    for j, v in enumerate(ts[: right + 1])
                ],
            }
            z = geometry(predict(tmp, "target", c, left, right, a, b)[0][-1])
            fit, why = alg.refine(z, points(right - 1, z, True), c)
            if why == "scan":
                recent = fit
        out = alg.history(a, b, dt, t, c, recent, ts[right] - ts[right - 1])
        return alg.floor_guard(out, b, points(right, b, True))
    else:
        out = alg.forecast(a, b, dt, t, c)
    if mode.startswith("T"):
        return alg.refine(out, points(i, out, False), c)[0]
    return out


count = Counter()
for d in load("runs.json"):
    k, l, r, i, m = [d[z] for z in ["case", "left", "right", "frame", "task"]]
    if m == "Gap":
        continue
    c = cases[k]
    f = ds[c["scene"]]["frames"]

    def pts(j, b, ordered):
        assert m == "History" and j <= r or (m.startswith("T") or m == "I") and j == i
        p, tr = scan(
            str(DATA / f[j]["path"]),
            tuple(
                (tuple(f[j][z]["rotation"]), tuple(f[j][z]["translation"]))
                for z in ["calib", "ego"]
            ),
        )
        ids = tr.query_ball_point(b[0][:2], 15)
        return p[ids if ordered else sorted(ids)]

    anchors = [
        tuple(
            tuple(labels[k][str(j)][key])
            for key in ("center_xyz", "size_wlh", "rotation_wxyz")
        )
        for j in (l, r)
    ]
    out = test(
        c["cat"], l, r, i, m, anchors, [x["ts"] / 1e6 for x in f[: max(i, r) + 1]], pts
    )
    assert all(np.allclose(a, b, atol=1e-7, rtol=0) for a, b in zip(out, d["box"])), (
        k,
        l,
        r,
        i,
        m,
        out,
        d["box"],
    )
    count[m] += 1
print(count)
