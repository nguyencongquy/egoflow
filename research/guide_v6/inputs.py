from io_data import *
from geometry import predict, strict, _score
from assistant3d import scan, rot, half
from proposal import *
import csv
from functools import lru_cache

ds = mini()
roster = load("../yaw_qc/roster.json")
labels = load("../yaw_qc/labels.json")
cases=load("cases.json")+load("extra.json")


def tup(b):
    return tuple(map(tuple, b))


def field(b):
    return tup([b[k] for k in ["center_xyz", "size_wlh", "rotation_wxyz"]])


def local(p, b):
    return np.einsum("ni,ij->nj", p - b[0], rot(b[2]))


def mask(p, b):
    return (abs(local(p, b)) <= half(b) + 1e-6).all(1)


def proxy(p, b):
    q = local(p, b)
    v = q[(abs(q) <= half(b)).all(1) & (q[:, 2] > -half(b)[2] + 0.10)]
    if len(v) < 6 or min(np.ptp(v, axis=0)) < 0.08:
        return None
    return tup(
        [
            np.einsum("ij,j->i", rot(b[2]), (v.max(0) + v.min(0)) * 0.5) + b[0],
            np.ptp(v, axis=0)[[1, 0, 2]],
            b[2],
        ]
    )


def raw(i):
    f = sc["frames"][i]
    return scan(
        str(DATA / f["path"]),
        tuple(
            (tuple(f[z]["rotation"]), tuple(f[z]["translation"]))
            for z in ["calib", "ego"]
        ),
    )


def cloud(i, b):
    p, t = raw(i)
    return p[sorted(t.query_ball_point(b[0][:2], 15))]


def clock(i):
    return sc["frames"][i]["ts"] / 1e6


def save(path, rows):
    with open(path + ".csv", "w") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


fits = []
segments = []
frames = []
demo = []
decisions = []


def evaluate(i, x):
    g = G[i]
    if not g or x is None:
        return 0, 0, None, None, None
    z = _score(tup(x), g)
    p = P[i]
    m = mask(p, x)
    n = mask(p, g)
    q = local(p[m & n], x)
    tight = (
        len(q) >= 0.9 * max(m.sum(), n.sum())
        and len(q) > 0
        and max(np.r_[half(x) - q.max(0), half(x) + q.min(0)]) <= 0.10
    )
    return (
        int(strict(z, cat) and tight),
        int(strict(z, cat)),
        z.xyz_err_m,
        z.yaw_err_deg,
        z.iou_3d,
    )


