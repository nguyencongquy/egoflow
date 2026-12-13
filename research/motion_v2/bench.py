from lab import *

cases = load("../yaw_qc/roster.json")
raw = {
    r["name"]: r
    for r in load_scene_sensor_records(
        rgb, scene_names=sorted(set(c["scene"] for c in cases))
    )
}
from n1_02b.config import load_config
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from n1_02b.server import create_server
import tempfile, sys

home = Path(__file__).resolve().parent
assert Path.cwd() == home
tmp = Path(tempfile.mkdtemp(dir=home, prefix="session-"))
cfg = load_config(
    host="127.0.0.1",
    port=0,
    db_path=tmp / "labels.sqlite3",
    data_root=rgb.resolve(),
    sample_dir=tmp / "sample",
    allowed_ingest_roots=(rgb.resolve(), tmp),
)
st = StudioStore(cfg.db_path)
svc = StudioService(st, cfg)
st.insert_batch(
    batch_id="lidar-qc",
    name="LiDAR · Phạm vi điểm đo",
    source_type="nuscenes",
    source_path="offline",
)
names = [
    "Xe tải trắng",
    "Bus NUS",
    "SUV đen vào cua",
    "Xe đổi hướng",
    "Xe bị che",
    "Người đi bộ · 1094",
    "Sedan bạc đi qua",
    "Toyota dừng lại",
]
data = load("../yaw_qc/labels.json")
rows = list(csv.DictReader(open("../yaw_qc/quality.csv")))
dest = tmp if "start" in sys.argv else home / "exports"
dest.mkdir(exist_ok=True)
for c, name in zip(cases, names):
    id = c["id"]
    k = "qc-" + id
    tid = "obj-" + id
    rs = [r for r in rows if r["case"] == id]
    f0 = rs[0]["frame"]
    f1 = rs[-1]["frame"]
    st.insert_scene_with_frames(
        scene_token=k,
        batch_id="lidar-qc",
        name=f"{id} · {name} · F{f0}–{f1}",
        description=c["scene"] + " · Mốc kiểm hình học độc lập",
        dataroot=str(rgb.resolve()),
        frames=raw[c["scene"]]["frames"],
    )
    st.update_scene_fields(k, auto_interpolate=False)

    def base():
        return dict(
            base_revision=st.get_scene(k).revision,
            role="admin",
            actor="offline-qc",
            track_id=tid,
        )

    if id == "05":
        a, b = (4, 5) if id == "05" else (17, 17)
    for j, (i, label) in enumerate(data[id].items()):
        svc.upsert_box(
            k,
            dict(
                **base(),
                frame_index=int(i),
                frame="global",
                nuscenes_category=c["cat"],
                **label,
                auto_extrapolate=True,
                attributes={
                    "qa_origin": "scan QC, see quality.csv for heading source",
                    "independent_human_review": False,
                },
            ),
        )
        if j == 0 and id == "05":
            svc.apply_track_op(
                k,
                dict(
                    **base(),
                    op="mark_absence",
                    start_frame=a,
                    end_frame=b,
                    reason="outside",
                    note="Mất quan sát sau vật cản",
                ),
            )
    svc = StudioService(StudioStore(cfg.db_path), cfg)
from geometry import _score, strict
from n1_02b.forward import predict_forward
from n1_02b.propagate import compute_track_interpolation, compute_bounded_extrapolation
from dataclasses import replace
from collections import Counter
from functools import lru_cache
from plane import floor
from assistant3d import scan
from raw import boxes as init
import hashlib

base = Path("../../EgoFlow-CVAT-P0-Recovery/source/n1_02b")


def fingerprint():
    source = {}
    for p in Path("../A/n1_02b").rglob("*.py"):
        q = base / p.relative_to("../A/n1_02b")
        assert q.read_bytes() == p.read_bytes(), p
        source[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return source


sig = fingerprint()
dump("source_hash.json", sig)
print(len(sig))
refs = load("../yaw_qc/plot.json")
results = []
cloud = {}
scenes = {}


def tup(b):
    return tuple(map(tuple, geometry(b)))


def localize(x, g):
    return mul(x - g[0], rot(g[2]))


def inside(p, g):
    return (abs(localize(p, g)) <= half(g) + 1e-7).all(1)


@lru_cache(None)
def getscan(k, i):
    f = sc["frames"][i]
    p = scan(
        str(DATA / f["path"]),
        tuple(
            (tuple(f[z]["rotation"]), tuple(f[z]["translation"]))
            for z in ["calib", "ego"]
        ),
    )[0]
    key = k + "-" + str(i)
    g = tup(bx[i]) if i in bx else sc["truth"][c["track"]][i][0]
    mask = inside(p, g) if i in bx else np.zeros(len(p), bool)
    if i in bx:
        assert sum(mask) == rr[i]["points"], (k, i, sum(mask), rr[i])
    v = localize(p, g)
    near = (abs(v) < half(g) + [2, 1.6, 0.8]).all(1)
    cloud[key] = dict(
        g=g if i in bx else None,
        center=g[0],
        axis=g[2],
        p=np.c_[v[near], mask[near]].round(4).tolist(),
        state=rr[i]["state"],
    )
    other = np.zeros(len(p), bool)
    for track, seq in sc["truth"].items():
        if track != c["track"] and i in seq:
            other |= inside(p, seq[i][0])
    return p, mask, other


def score(task, start, end, i, b, mode):
    p, ref, other = getscan(id, i)
    m = inside(p, b)
    d = dict(
        case=id,
        task=task,
        left=start,
        right=end,
        frame=i,
        step=i - (start if task in ["I", "Hold", "Gap"] else end),
        mode=mode,
        state=rr[i]["state"],
        n=int(m.sum()),
        qc_n=int(ref.sum()),
        neighbors=int((other & m).sum()),
        shared=int((m & ref).sum()),
        xyz=None,
        yaw=None,
        iou=None,
        bottom=None,
        recall=None,
        purity=None,
        slack=None,
        strict=None,
        tight=None,
        pass_both=None,
        box=b,
    )
    if i in bx:
        g = tup(bx[i])
        z = _score(b, g)
        insidepts = localize(p[m & ref], b)
        h = half(b)
        slack = (
            float(max(np.r_[h - insidepts.max(0), h + insidepts.min(0)]))
            if len(insidepts)
            else None
        )
        recall = d["shared"] / d["qc_n"]
        purity = d["shared"] / max(1, d["n"])
        ok = int(strict(z, c["cat"]))
        fit = int(
            recall >= 0.90
            and purity >= 0.90
            and slack is not None
            and slack <= 0.10
            and not d["neighbors"]
        )
        d.update(
            xyz=z.xyz_err_m,
            yaw=z.yaw_err_deg,
            iou=z.iou_3d,
            bottom=b[0][2] - g[0][2] - (b[1][2] - g[1][2]) / 2,
            recall=recall,
            purity=purity,
            slack=slack,
            strict=ok,
            tight=fit,
            pass_both=ok * fit,
        )
    results.append(d)


from motion import floor_guard, forecast, refine, history as hist_predict


def nearby(idx, base):
    f = sc["frames"][idx]
    p, tree = scan(
        str(DATA / f["path"]),
        tuple(
            (tuple(f[z]["rotation"]), tuple(f[z]["translation"]))
            for z in ["calib", "ego"]
        ),
    )
    return p[tree.query_ball_point(base[0][:2], 15)]


past = {}


def adapt(task, l, r, i, x):
    base = tup(x)
    cat = c["cat"]
    if task in ("Studio", "CV"):
        ts = lambda j: fr[j].timestamp_us / 1e6
        base = forecast(tup(bx[l]), tup(bx[r]), ts(r) - ts(l), ts(i) - ts(r), cat)
        score(task, l, r, i, base, "damped")
        if task == "Studio":
            if (id, l, r) not in past:
                recent = None
                if r - l > 1:
                    z = compute_track_interpolation(
                        fr, [bx[l], bx[r]], curve_mode="auto"
                    )[0][-1]
                    assert z.frame_index == r - 1
                    fit, why = refine(tup(z), nearby(r - 1, tup(z)), cat)
                    if why == "scan":
                        recent = fit
                past[id, l, r] = recent
            look = hist_predict(
                tup(bx[l]),
                tup(bx[r]),
                ts(r) - ts(l),
                ts(i) - ts(r),
                cat,
                past[id, l, r],
                ts(r) - ts(r - 1),
            )
            look = floor_guard(look, tup(bx[r]), nearby(r, tup(bx[r])))
            score("History", l, r, i, look, "past_only")

    elif task == "Hold":
        score(task, l, r, i, base, "hold")
    p = scan(
        str(DATA / sc["frames"][i]["path"]),
        tuple(
            (
                tuple(sc["frames"][i][z]["rotation"]),
                tuple(sc["frames"][i][z]["translation"]),
            )
            for z in ["calib", "ego"]
        ),
    )[0]
    near = p[np.sum((p[:, :2] - base[0][:2]) ** 2, axis=1) < 15**2]
    new, why = refine(base, near, cat)
    score(task if task in ("Gap", "I") else "T" + task, l, r, i, new, why)


for c in cases:
    id = c["id"]
    k = "qc-" + id
    sc = ds[c["scene"]]
    fr = st.list_frames(k)
    bx = {b.frame_index: b for b in st.list_track_boxes(k, "obj-" + id)}
    rr = {x["row"]["frame"]: x["row"] for x in refs[id]}
    for i in rr:
        getscan(id, i)
    scenes[id] = []
    for a, h in [(0, 2), (8, 13)] if id == "05" else [(c["a"], c["b"])]:
        scenes[id].append([a, h])
        for l in range(a, h):
            if l not in bx:
                continue
            for r in range(l + 2, h + 1):
                if r not in bx:
                    continue
                specs, _ = compute_track_interpolation(
                    fr, [bx[l], bx[r]], curve_mode="auto"
                )
                assert len(specs) == r - l - 1
                for x in specs:
                    adapt("I" if (l, r) == (a, h) else "Gap", l, r, x.frame_index, x)
        for task, history in [("Hold", [a]), ("CV", [a, a + 1])]:
            last = history[-1]
            targets = [query(sc, "obj", i) for i in range(last + 1, h + 1)]
            for x in predict_forward(
                [anchor(sc, "obj", j, tup(bx[j])) for j in history],
                targets,
                method="hold" if task == "Hold" else "cv",
                cutoff_timestamp_us=sc["frames"][last]["ts"],
            ):
                adapt(task, a, last, x.frame_index, x)
        for j in range(a + 1, h):
            if j not in bx:
                continue
            l = min(i for i in bx if max(a, j - 4) <= i < j)
            preds = compute_bounded_extrapolation(
                fr,
                [bx[l], replace(bx[j], attributes={"auto_extrapolate": True})],
                [],
                end_frame=h,
            )
            for x in preds:
                adapt("Studio", l, j, x.frame_index, x)
print(Counter(x["task"] for x in results))
assert fingerprint() == sig
dump("cloud.json", cloud)
dump("runs.json", results)
with open("frames.csv", "w") as f:
    w = csv.DictWriter(f, fieldnames=list(results[0]))
    w.writeheader()
    for d in results:
        w.writerow(dict(d, box=json.dumps(d["box"])))
