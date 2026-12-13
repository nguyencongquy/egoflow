from io_data import *
from geometry import predict, strict, _score
from assistant3d import scan, rot, half
from old import *
import csv
from functools import lru_cache

ds = mini()
roster = load("../yaw_qc/roster.json")
labels = load("../yaw_qc/labels.json")
cases = roster.copy()
for s, x in ds.items():
    if x["log"] in {c["log"] for c in roster}:
        continue
    for tr, t in sorted(x["truth"].items()):
        starts = [
            r[0]
            for r in runs(
                [
                    i
                    for i, v in t.items()
                    if v[3] >= 8
                    and v[1]
                    in [
                        "vehicle.car",
                        "vehicle.truck",
                        "vehicle.bus.rigid",
                        "human.pedestrian.adult",
                    ]
                ]
            )
            if len(r) >= 9
        ]
        if starts:
            cases.append(
                dict(
                    scene=s,
                    track=tr,
                    cat=t[starts[0]][1],
                    id="X" + str(len(cases) - 7),
                    a=starts[0],
                    b=starts[0] + 8,
                    log=x["log"],
                )
            )
dump("cases.json", cases)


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


for c in cases:
    k = c["id"]
    dev = not k.startswith("X")
    sc = ds[c["scene"]]
    tr = c["track"]
    cat = c["cat"]
    a = c["a"]
    end = c["b"]
    G = {}
    P = {}
    inputs = {}
    reasons = {}
    for i in range(a, end + 1):
        if dev:
            v = labels[k].get(str(i))
            g = field(v) if v and v.get("center_xyz") else None
        else:
            g = proxy(raw(i)[0], sc["truth"][tr][i][0])
        G[i] = g
        if not g:
            continue
        P[i]=cloud(i,g)
    if G[a]:
        b=G[a]; print(k,cat[8:11],sum(mask(P[a],b)),np.round(b[1],1),round(np.linalg.norm(np.subtract(sc['truth'][tr][a][0][0],sc['truth'][tr][end][0][0])),1),round(delta(b,G[end])[0],1) if G[end] else '-')
