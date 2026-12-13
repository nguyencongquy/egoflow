"""Export offline EgoFlow dashboard data from versioned evaluation artifacts."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V7 = ROOT / "research/guide_v7"
OUT = ROOT / "dashboard-data"
NAMES = [
    "Truck",
    "NUS bus",
    "Turning SUV",
    "Speed change",
    "Occlusion",
    "Pedestrian",
    "Sedan",
    "Toyota",
]


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def group(rows, *keys):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in keys)].append(row)
    return result


def validate(ok, message):
    if not ok:
        raise ValueError(message)


def compare(rows):
    valid = [r for r in rows if int(r["valid"])]
    pairs = [(int(r["A_pass"]), int(r["B_pass"])) for r in valid]
    return dict(
        total=len(rows),
        valid=len(valid),
        v6=sum(a for a, b in pairs),
        v7_trial=sum(b for a, b in pairs),
        rescued=pairs.count((0, 1)),
        broken=pairs.count((1, 0)),
    )


def sequence(rows, task):
    windows = group(rows, "case", "l", "r")
    if task == "P":
        windows = {k: v for k, v in windows.items() if len(v) == 4}
    result = dict(n=len(windows), fully_scored=0, v6=0, v7_trial=0)
    for (_, left, right), frames in windows.items():
        expected = (
            range(int(right) + 1, int(right) + 5)
            if task == "P"
            else range(int(left) + 1, int(right))
        )
        validate(sorted(int(r["i"]) for r in frames) == list(expected), "Window gap")
        if all(int(r["valid"]) for r in frames):
            result["fully_scored"] += 1
            for arm, name in [("A", "v6"), ("B", "v7_trial")]:
                result[name] += int(all(int(r[arm + "_pass"]) for r in frames))
    return result


def frame(r):
    valid = bool(int(r["valid"]))
    item = dict(
        case=r["case"],
        task=r["task"],
        left=int(r["l"]),
        right=int(r["r"]),
        frame=int(r["i"]),
        valid=valid,
    )
    for arm, name in [("A", "v6"), ("B", "v7_trial")]:
        data = {
            "emitted": bool(int(r[arm + "_emitted"])),
            "pass": bool(int(r[arm + "_pass"])) if valid else None,
        }
        for key in ("center", "yaw", "iou"):
            value = r[arm + "_" + key]
            data[key] = round(float(value), 6) if valid and value else None
        item[name] = data
    return item


def studio_replay():
    """Summarize paired Studio outputs without mixing them with the research trial."""
    groups = group(read(ROOT / "docs/STUDIO_QC.csv"), "task")
    result = {}
    for key, task in [("I", "interval"), ("P", "forecast"), ("T", "preview")]:
        rows = groups[(task,)]
        identities = {(r["case"], r["start"], r["frame"]) for r in rows}
        validate(rows and len(rows) == len(identities), f"Missing or duplicate {task} rows")
        result[key] = {
            "n": len(rows),
            **{
                column: round(sum(float(r[column]) for r in rows) / len(rows), 6)
                for column in ("before_iou", "after_iou", "before_xyz", "after_xyz")
            },
        }
    return result


def build():
    rows = read(V7 / "paired.csv")
    idx = [r for k in "0XZ" for r in read(V7 / k / "index.csv")]
    ids = {r["case"] for r in idx}
    validate(len(ids) == len(idx) == len({r["track"] for r in idx}), "Duplicate ID")
    validate(
        len(group(rows, "case", "task", "l", "r", "i")) == len(rows), "Duplicate score"
    )
    scored = {r["case"] for r in rows if int(r["valid"])}
    validate(
        scored == {r["case"] for r in idx if int(r["valid"])}, "Unexpected coverage"
    )
    tasks = {t: g for (t,), g in group(rows, "task").items()}
    metrics = {t: compare(g) for t, g in tasks.items()}
    qc = [r for r in rows if r["cohort"] == "QC"]
    roster = json.loads((V7.parent / "yaw_qc/roster.json").read_text(encoding="utf-8"))
    labels = json.loads((V7.parent / "yaw_qc/labels.json").read_text(encoding="utf-8"))
    cards = []
    for c in sorted(roster, key=lambda x: x["id"]):
        key = c["id"]
        base = next(r for r in idx if r["case"] == key)
        validate(
            all(c[k] == base[k] for k in ("scene", "track", "cat"))
            and (c["a"], c["b"]) == (int(base["start"]), int(base["end"]))
            and str(c["a"]) in labels[key],
            f"QC mismatch {key}",
        )
        sample = [r for r in qc if r["case"] == key and r["task"] in ("I", "P", "T")]
        windows = [
            dict(task=t, left=int(l), right=int(r), **compare(g))
            for (t, l, r), g in group(sample, "task", "l", "r").items()
        ]
        cards.append(
            dict(
                **c,
                title=NAMES[int(key) - 1],
                windows=windows,
                outside_inclusive=[[4, 5]] if key == "05" else [],
            )
        )
    validate({c["id"] for c in cards} == {r["case"] for r in qc}, "QC coverage")
    overview = dict(
        indexed_tracks=len(idx),
        scored_tracks=len(scored),
        unscored_ids=sorted(ids - scored),
        demo_cases=len(cards),
        demo_interpolation=compare([r for r in qc if r["task"] == "I"]),
        clean_anchors=metrics["clean"],
        evidence="retrospective",
    )
    flags = read(V7 / "flags.csv")
    ground = {}
    for t in ["I", "L", "noise"]:
        part = [r for r in flags if r["task"] == t]
        pairs = group(part, "case", "i")
        emitted = {
            (r["case"], r["i"])
            for r in tasks[t]
            if int(r["A_emitted"]) and int(r["B_emitted"])
        }
        validate(set(pairs) == emitted, f"Flags do not match predictions for {t}")
        for pair in pairs.values():
            validate(
                sorted(r["arm"] for r in pair) == ["A", "B"]
                and bool(pair[0]["road"]) == bool(pair[1]["road"]),
                "Unpaired flags",
            )
        ground[t] = dict(
            paired=len(pairs),
            road_available=sum(bool(g[0]["road"]) for g in pairs.values()),
        )
        for arm, name in [("A", "v6"), ("B", "v7_trial")]:
            side = [r for r in part if r["arm"] == arm]
            ground[t][name] = dict(
                road=sum(int(float(r["road"])) for r in side if r["road"]),
                neighbor=sum(int(r["neighbor"]) for r in side),
            )
        if t in ("I", "L"):
            ground[t]["ground_only_pass"] = sum(
                int(r["C_pass"]) for r in tasks[t] if int(r["valid"])
            )
    audit = read(V7.parent / "Audit_before_V12/frames.csv")
    valid = [r for r in audit if int(r["valid"])]
    validate(
        len(valid) == metrics["L"]["valid"]
        and sum(int(r["v7"]) for r in valid) == metrics["L"]["v7_trial"],
        "Audit mismatch",
    )
    limits = dict(
        whole_windows={t: sequence(tasks[t], t) for t in ("I", "L", "P")},
        reference_assisted_qc=dict(
            valid=len(valid),
            **{
                k: sum(int(r[k]) for r in valid)
                for k in ("V8_quality", "V9_cluster", "V10", "V11")
            },
        ),
        independent_holdout=False,
        cvat_time_saved=None,
        human_edits_saved=None,
    )
    return {
        "overview": overview,
        "studio-replay": studio_replay(),
        "algorithm-comparison": metrics,
        "demo-cases": cards,
        "per-frame-results": [frame(r) for r in qc if r["task"] in ("I", "P", "T")],
        "ground-segmentation": ground,
        "research-limitations": limits,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="Fail on missing or outdated files"
    )
    args = parser.parse_args()
    if not args.check:
        OUT.mkdir(exist_ok=True)
    for name, value in build().items():
        dest = OUT / (name + ".json")
        data = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.check:
            validate(dest.read_text(encoding="utf-8") == data, f"Stale file {dest}")
        else:
            dest.write_text(data, encoding="utf-8")
