import v7
import inputs as D
from inputs import *
from v6 import state, fit_anchor, predict_unseen, update, measured
import v6, proposal, sys
from motion import forecast, advance
from dataclasses import asdict

group = sys.argv[1]
dest = Path(group)
dest.mkdir(exist_ok=True)
records = []
states = []
windows = []
trace = []
index = []
for c in cases:
    k = c["id"]
    if k[0] != group:
        continue
    tr = c["track"]
    sc = D.sc = ds[c["scene"]]
    cat = D.cat = c["cat"]
    a = c["a"]
    end = c["b"]
    G = D.G = {}
    P = D.P = {}
    rawtruth = sc["truth"][tr]
    spans = [(a, end, "I")]
    if k == "05":
        spans = [(a, 2, "I"), (8, end, "I")]
    if group != "0" and all(i in rawtruth for i in range(a, a + 17)):
        spans.append((a, a + 16, "L"))
    for i in range(a, spans[-1][1] + 1):
        if group == "0":
            v = labels[k].get(str(i))
            g = field(v) if v and v.get("center_xyz") else None
        else:
            g = proxy(raw(i)[0], rawtruth[i][0])
        G[i] = g
        if g:
            P[i] = cloud(i, g)
    index.append(
        dict(
            case=k,
            scene=c["scene"],
            track=tr,
            cat=cat,
            start=a,
            end=end,
            valid=sum(bool(G[i]) for i in range(a, end + 1)),
            long=int(spans[-1][2] == "L"),
        )
    )

    def pair(task, l, r, i, A, B, C=None):
        row = dict(
            case=k,
            task=task,
            l=l,
            r=r,
            i=i,
            step=i - l if task[0] in "IL" else i - r,
            valid=int(bool(G[i])),
        )
        for name, x in [("A", A), ("B", B), ("C", C)]:
            score = evaluate(i, x)
            row[name + "_emitted"] = int(x is not None)
            for key, v in zip(["pass", "strict", "center", "yaw", "iou"], score):
                row[name + "_" + key] = v
            if x is not None:
                trace.append([k, task, l, r, i, name, x])
        records.append(row)

    for i in range(a, end + 1):
        if not G[i]:
            continue
        g = G[i]
        bad = (tuple(np.array(g[0]) + R(yaw(g[2]))[:, 1] * 2), g[1], g[2])
        for name, x in [("clean", g), ("noise", noise(g, tr, i)), ("gross", bad)]:
            p = cloud(i, x)
            A = fit_anchor(x, p, cat)[0]
            B = v7.fit_anchor(x, p, cat)[0]
            if name == "clean":
                assert tup(B) == tup(g)
            pair(
                name,
                i,
                i,
                i,
                A,
                B,
                (
                    v7.refine(A, p, cat, hand=True, ablation="ground")
                    if name == "noise"
                    else None
                ),
            )
    for l, r, tag in spans:
        for mode in [tag, tag + "noise"] if tag == "I" else [tag]:
            valid = G[l] and G[r]
            windows.append(
                dict(
                    case=k,
                    task=mode,
                    l=l,
                    r=r,
                    interior=r - l - 1,
                    eligible=int(bool(valid)),
                    available=sum(bool(G[i]) for i in range(l + 1, r)),
                )
            )
            if not valid:
                continue
            u, v = G[l], G[r]
            if mode.endswith("noise"):
                u, v = noise(u, tr, l), noise(v, tr, r)
            S = state(u, v, clock(r) - clock(l), cloud(l, u), cloud(r, v), cat)
            unreg = v6.State(
                tuple(u[0]),
                tuple(np.subtract(v[0], u[0])),
                v6.turn(yaw(v[2]) - yaw(u[2])),
                S.seconds,
                1.0,
                False,
            )
            states.append(dict(case=k, task=mode, l=l, r=r, **asdict(S)))
            for y in predict(sc, tr, cat, l, r, u, v)[0]:
                i = y.frame_index
                b = geometry(y)
                p = cloud(i, b)
                A = proposal.between(b, p, cat, u, v)
                B = measured(b, p, u, v, cat, S, clock(i) - clock(l), A)
                A = B
                C = (
                    (v7.refine(A[0], p, cat, (u, v), ablation="ground"), "scan")
                    if A[1] == "scan"
                    else A
                )
                B = (v7.refine(A[0], p, cat, (u, v)), "scan") if A[1] == "scan" else A
                pair(
                    mode,
                    l,
                    r,
                    i,
                    A[0] if A[1] == "scan" else None,
                    B[0] if B[1] == "scan" else None,
                    C[0] if C[1] == "scan" else None,
                )
    for seq in runs([i for i in range(a, end + 1) if G[i]]):
        if len(seq) < 3:
            continue
        l, r = seq[:2]
        x, y = G[l], G[r]
        dt = clock(r) - clock(l)
        S = state(x, y, dt, P[l], P[r], cat)
        states.append(dict(case=k, task="P", l=l, r=r, **asdict(S)))
        predictions = [
            (
                i,
                predict_unseen(x, y, S, clock(i) - clock(r), cat),
                v7.predict_unseen(x, y, S, clock(i) - clock(r), cat),
            )
            for i in seq[2:6]
        ]
        unreg = v6.State(
            tuple(x[0]),
            tuple(np.subtract(y[0], x[0])),
            v6.turn(yaw(y[2]) - yaw(x[2])),
            dt,
            1.0,
            False,
        )
        for i, A, B in predictions:
            pair(
                "P",
                l,
                r,
                i,
                A,
                B,
                predict_unseen(x, y, unreg, clock(i) - clock(r), cat),
            )
        i = r + 1
        h = clock(i) - clock(r)
        A = advance(x, y, dt, h, cat, cloud(i, y))
        A = update(x, y, S, h, cat, cloud(i, y), A)
        B = v7.update(x, y, S, h, cat, cloud(i, y))
        pair(
            "T",
            l,
            r,
            i,
            A[0] if A[1] == "scan" else None,
            B[0] if B[1] == "scan" else None,
        )
    print(k, flush=True)
for name, rows in [
    ("frames", records),
    ("states", states),
    ("windows", windows),
    ("index", index),
]:
    save(str(dest / name), rows)
dump(dest / "boxes.json", trace)
