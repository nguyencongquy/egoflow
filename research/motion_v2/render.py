from io_data import *
from assistant3d import *
import itertools, csv

D = load("checked.json") + load("seq_view.json")
C = load("cloud.json")
for x in C.values():
    x["p"] = np.array(x["p"]).reshape(-1, 4).round(5).tolist()
from paired import base, key

for d in D:
    old = base[key(d)]
    d["old"] = {k: old[k] for k in ("pass_both", "xyz", "yaw", "recall", "iou", "mode")}

    x = C[d["case"] + "-" + str(d["frame"])]
    b = d.pop("box")
    t = (
        mul(np.array(list(itertools.product([-1, 1], repeat=3))) * half(b), rot(b[2]).T)
        + b[0]
    )
    d["corners"] = mul(t - x["center"], rot(x["axis"])).round(5).tolist()
    before = old["box"]
    t = (
        mul(
            np.array(list(itertools.product([-1, 1], repeat=3))) * half(before),
            rot(before[2]).T,
        )
        + before[0]
    )
    d["old"]["corners"] = mul(t - x["center"], rot(x["axis"])).round(5).tolist()
    d["ext"] = half(x["g"]).tolist() if x["g"] else None
    a = np.array(x["p"]).reshape(-1, 4)
    w = mul(a[:, :3], rot(x["axis"]).T) + x["center"]
    d["hit"] = np.where((abs(mul(w - b[0], rot(b[2]))) <= half(b)).all(1))[0].tolist()
Path("LiDAR.html").write_text(
    Path("template.html")
    .read_text()
    .replace("DATASET", json.dumps([D, C], ensure_ascii=False, separators=(",", ":")))
)
