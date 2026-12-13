from pathlib import Path

# Use identical input and scoring functions, suppress writes from evaluation harness.
exec(
    Path("run.py")
    .read_text()
    .split("        bad =")[0]
    .replace('dump("cases.json", cases)', "")
    .replace("for c in cases:", "for c in []:")
)
import policy as old

track = []
small = []
near = []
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
    for i in range(a, end + 1):
        if dev:
            v = labels[k].get(str(i))
            g = field(v) if v and v.get("center_xyz") else None
        else:
            g = proxy(raw(i)[0], sc["truth"][tr][i][0])
        G[i] = g
        if g is None:
            continue
        P[i] = cloud(i, g)
        # Simulated hand margin plus a slight displacement and rotation.
        h = noise(g, tr, i)
        theta = math.remainder(yaw(h[2]) - yaw(g[2]),2*math.pi) * 0.12
        b = (
            tuple(np.array(g[0]) + 0.055 * np.subtract(h[0], g[0])),
            tuple(np.array(g[1]) + 0.055),
            quat_mul(quat_from_yaw(theta), g[2]),
        )
        p = cloud(i, b)
        small.append(
            dict(
                case=k,
                frame=i,
                initial=evaluate(i, b)[0],
                A=evaluate(i, old.suggest(b, p, cat)[0])[0],
                B=evaluate(i, suggest(b, p, cat)[0])[0],
            )
        )
    for l in ([a, 8] if k == "05" else [a]):
        for tag, func in [("A", old.guide), ("B", guide)]:
            r, why, t = (
                func(G[l], cat, l, end, clock, cloud) if G[l] else (l, "none", [])
            )
            for i in range(l + 1, end + 1):
                hit = next((z["box"] for z in t if z["i"] == i and i <= r), None)
                v = evaluate(i, hit)
                track.append(
                    dict(
                        case=k,
                        l=l,
                        i=i,
                        arm=tag,
                        available=int(bool(G[i])),
                        emitted=int(bool(hit)),
                        passed=v[0],
                        strict=v[1],
                        center=v[2],
                        yaw=v[3],
                        iou=v[4],
                    )
                )
    for left, right in ([(a, 2), (8, end)] if k == "05" else [(a, end)]):
        if not G[left] or not G[right]:
            continue
        for z in predict(sc, tr, cat, left, right, G[left], G[right])[0]:
            i = z.frame_index
            b = geometry(z)
            p = cloud(i, b)
            for tag, (x, status) in [
                ("A", old.between(b,p,cat,G[left],G[right])),
                ("B", between(b, p, cat, G[left], G[right])),
            ]:
                emit = status == "scan"
                v = evaluate(i, x if emit else None)
                overlap = 0
                if emit:
                    pts = p[mask(p, x)]
                    for tid, seq in sc["truth"].items():
                        if (
                            tid != tr
                            and i in seq
                            and np.linalg.norm(np.subtract(seq[i][0][0], x[0])) < 18
                        ):
                            if mask(pts, seq[i][0]).any():
                                overlap = 1
                                break
                near.append(
                    dict(
                        case=k,
                        i=i,
                        arm=tag,
                        available=int(bool(G[i])),
                        emitted=int(emit),
                        passed=v[0],
                        strict=v[1],
                        center=v[2],
                        yaw=v[3],
                        iou=v[4],
                        neighbor=overlap,
                    )
                )
save("tracking", track)
save("margin", small)
save("direct", near)
