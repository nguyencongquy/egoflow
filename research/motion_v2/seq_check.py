from io_data import *
from assistant3d import *
from geometry import strict, _score
import csv
from collections import Counter

s = open("checks.py").read()
exec(s[: s.index("for d in D:")])
output = []
extended = []
for condition in ["clean", "noise"]:
    counts = Counter()
    for d in load("seq_" + condition + ".json"):
        k = d["case"]
        i = d["frame"]
        b = d["box"]
        g = cl[k + "-" + str(i)]["g"]
        ref = next(
            x.copy()
            for x in D
            if x["task"] == "TStudio"
            and x["case"] == k
            and x["frame"] == i
            and x["right"] == d["right"]
        )
        ref.update(task="Sequential", box=b, mode="sequential_" + d["mode"])
        if g is None:
            assert d["right"] == i - 1
            if condition == "clean":
                extended.append(ref)
            continue
        p, qc, road = raw(k, i)
        h = half(b)
        v = mul(p - b[0], rot(b[2]))
        m = (abs(v) <= h + 1e-7).all(1)
        z = _score(tuple(map(tuple, b)), tuple(map(tuple, g)))
        common = v[m & qc]
        slack = (
            max(np.r_[h - common.max(0), h + common.min(0)]) if len(common) else None
        )
        other = 0
        for tid, tr in ds[C[k]["scene"]]["truth"].items():
            if tid == C[k]["track"] or i not in tr:
                continue
            a = tr[i][0]
            other += int(
                (abs(mul(p[m] - a[0], rot(a[2]))) <= half(a) + 1e-7).all(1).sum()
            )
        ok = int(
            strict(z, C[k]["cat"])
            and len(common) >= 0.9 * max(m.sum(), qc.sum())
            and slack <= 0.1
            and not other
            and not (m & road).any()
        )
        counts[k] += ok
        if condition == "clean":
            ref.update(
                n=int(m.sum()),
                neighbors=other,
                shared=len(common),
                xyz=z.xyz_err_m,
                yaw=z.yaw_err_deg,
                iou=z.iou_3d,
                bottom=b[0][2] - g[0][2] - (b[1][2] - g[1][2]) / 2,
                recall=float(len(common) / qc.sum()),
                purity=float(len(common) / max(1, m.sum())),
                slack=slack,
                strict=int(strict(z, C[k]["cat"])),
                tight=int(
                    len(common) >= 0.9 * max(m.sum(), qc.sum())
                    and slack <= 0.1
                    and not other
                    and not (m & road).any()
                ),
                pass_both=ok,
                near_ground=int(sum(m & road)),
                miss=float(max(0, np.max(abs(v[qc]) - h))),
            )
            extended.append(ref)
        output.append(
            dict(
                condition=condition,
                case=k,
                left=d["left"],
                right=d["right"],
                frame=i,
                step=i - d["right"],
                passed=ok,
                xyz=z.xyz_err_m,
                yaw=z.yaw_err_deg,
                iou=z.iou_3d,
                recall=len(common) / qc.sum(),
                ground=sum(m & road),
                other=other,
                box=json.dumps(b),
            )
        )
    print(condition, counts, sum(counts.values()))
with open("sequential.csv", "w") as f:
    w = csv.DictWriter(f, fieldnames=list(output[0]))
    w.writeheader()
    w.writerows(output)

dump("seq_view.json", extended)
