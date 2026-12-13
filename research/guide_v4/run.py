from io_data import *
from geometry import predict, strict, _score
from assistant3d import scan, rot, half
from policy import *
import csv
from functools import lru_cache

ds = mini()
oldgap={(x['case'],int(x['l']),x['mode']):int(x['r']) for x in csv.DictReader(open('../guide_v3/verified/decisions.csv'))}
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
assert cases==load("../guide_v3/verified/cases.json")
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
        P[i] = cloud(i, g)
        bad = (tuple(np.array(g[0]) + R(yaw(g[2]))[:, 1] * 2), g[1], g[2])
        for mode, b in [("clean", g), ("noise", noise(g, tr, i)), ("gross", bad)]:
            f, why = suggest(b, cloud(i, b), cat)
            inputs[i, mode] = b
            inputs[i, mode + "Fit"] = f
            reasons[i, mode] = why
            v = evaluate(i, b)
            w = evaluate(i, f)
            fits.append(
                dict(
                    case=k,
                    i=i,
                    mode=mode,
                    why=why,
                    before=v[0],
                    after=w[0],
                    xyz0=v[2],
                    xyz1=w[2],
                    yaw0=v[3],
                    yaw1=w[3],
                    iou0=v[4],
                    iou1=w[4],
                )
            )

    @lru_cache(None)
    def test(l, r, mode):
        out = {}
        if r <= l + 1 or not G[l] or not G[r]:
            return out
        boxes = predict(sc, tr, cat, l, r, inputs[l, mode], inputs[r, mode])[0]
        for box in boxes:
            i = box.frame_index
            b = geometry(box)
            x, why = between(b,cloud(i,b),cat,inputs[l,mode],inputs[r,mode])
            val = evaluate(i, x if why == "scan" else None)
            out[i] = (x if why == "scan" else None, val)
            frames.append(
                dict(
                    case=k,
                    l=l,
                    r=r,
                    i=i,
                    mode=mode,
                    status=why,
                    auto=evaluate(i, b)[0],
                    auto_strict=evaluate(i, b)[1],
                    available=int(bool(G[i])),
                    passed=val[0],
                    strict=val[1],
                    center=val[2],
                    yaw=val[3],
                    iou=val[4],
                )
            )
        return out

    for l in ([a, 8] if k == "05" else [a]):
        for mode in ["clean", "noise", "noiseFit", "cleanFit"]:
            if G[l]:
                r, why, trace = guide(inputs[l, mode], cat, l, end, clock, cloud)
            else:
                r, why, trace = l, "Thiếu mốc đầu", []
            decisions.append(
                dict(
                    case=k,
                    l=l,
                    mode=mode,
                    r=r,
                    gap=r - l,
                    reason=why,
                    seen=trace[-1]["i"] if trace else l,
                )
            )
            options = {
                "adaptive": r,
                "fixed4": min(l + 4, end),
                "fixed8": min(l + 8, end),
                "end": end,
            }
            if not dev and mode == "clean":
                options.update({str(d): l + d for d in range(9)})
            if dev and k=="05" and l==a:options["split"]=2
            options["oldgap"]=oldgap[k,l,mode]
            for name, j in options.items():
                out = test(l, j, mode)
                n = max(0, j - l - 1)
                good = sum(v[1][0] for v in out.values())
                valid = int(j > l and all(G[i] for i in range(l, j + 1)))
                segments.append(
                    dict(
                        case=k,
                        l=l,
                        r=j,
                        mode=mode,
                        policy=name,
                        gap=j - l,
                        valid=valid,
                        total=n,
                        good=good,
                        errors=n - good,
                        complete=int(valid and n > 0 and good == n),
                        usable=good * valid,
                        anchor_ok=int(
                            j > l
                            and G[l] != None
                            and G[j] != None
                            and all(evaluate(i, inputs[i, mode])[0] for i in [l, j])
                        ),
                    )
                )
            if dev:
                out = test(l, r, mode)
                hist = {h["i"]: h for h in trace}
                views = []
                for i in range(l, max(r, max(hist, default=l)) + 1):
                    x = inputs.get((i, mode)) if i in (l, r) else out.get(i, (None,))[0]
                    b = G[i] or x or hist.get(i, {}).get("box") or inputs[l, mode]
                    p = cloud(i, b)
                    q = local(p, b)
                    p = p[(abs(q) < half(b) + [2, 1.8, 0.8]).all(1)]
                    views.append(
                        dict(
                            i=i,
                            g=G[i],
                            x=x,
                            peek=hist.get(i, {}).get("box"),
                            n=hist.get(i, {}).get("n"),
                            p=p.round(4).tolist(),
                            quality=evaluate(i, x),
                            input=(
                                inputs.get(
                                    (
                                        i,
                                        (
                                            "noise"
                                            if mode.startswith("noise")
                                            else "clean"
                                        ),
                                    )
                                )
                                if i in (l, r)
                                else None
                            ),
                        )
                    )
                demo.append(
                    dict(
                        k=k,
                        l=l,
                        r=r,
                        why=why,
                        mode=mode,
                        seconds=round(clock(r) - clock(l), 2),
                        views=views,
                        first=reasons[
                            l, "noise" if mode.startswith("noise") else "clean"
                        ],
                    )
                )
    if k == "08":
        dump("demo.json", demo)
    print(k, flush=True)
for name, rows in [
    ("fits", fits),
    ("segments", segments),
    ("frames", frames),
    ("decisions", decisions),
]:
    save(name, rows)
