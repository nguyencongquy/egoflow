"""Rebuild the team summary from archived, paired measurements. No training or sensor access."""

from collections import defaultdict
from pathlib import Path
import argparse
import csv
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1] / "research"
REPORT = ROOT / "v8_v11_metrics.json"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def index(records):
    data = {(r["case"], int(r["i"])): r for r in records}
    check(len(data) == len(records), "Duplicate case/frame")
    return data


def paired(data, before, after):
    check(all(r[before] != "" and r[after] != "" for r in data), "Missing pair")
    pairs = [(float(r[before]), float(r[after])) for r in data]
    check(all(x in (0, 1) and y in (0, 1) for x, y in pairs), "Expected pass flags")
    return dict(
        n=len(pairs),
        before=sum(x == 1 for x, y in pairs),
        after=sum(y == 1 for x, y in pairs),
        rescued=sum(x < y for x, y in pairs),
        broken=sum(x > y for x, y in pairs),
    )


def matches_freeze(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() == digest:
        return True
    # Git can check out these LF text files with CRLF on Windows.
    # Keep CSV (-text) and binary artifacts byte-exact.
    return path.suffix in {".py", ".json"} and (
        hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() == digest
    )


def verify_freezes():
    for folder in ("V8_motion", "V8_quality", "V8_research", "V10", "V11"):
        for name in (
            "freeze.txt",
            "frozen_policy.txt",
            "additive.sha256",
            "frozen.txt",
            "transfer.lock",
            "guard.lock",
            "lock.txt",
        ):
            file = ROOT / folder / name
            if not file.exists():
                continue
            for line in file.read_text().splitlines():
                digest, rel = line.split(maxsplit=1)
                path = (file.parent / rel).resolve()
                check(
                    path.is_relative_to(ROOT) and matches_freeze(path, digest),
                    str(path),
                )


def build():
    verify_freezes()
    stages = index(rows("Audit_before_V12/stages.csv"))
    valid = {k: v for k, v in stages.items() if v["valid"] == "1"}
    check((len(stages), len(valid)) == (1065, 1035), "Unexpected denominator")
    tracks = defaultdict(list)
    for (track, i), r in stages.items():
        tracks[track].append(r)
    check(
        len(tracks) == 71
        and all(
            sorted(int(r["step"]) for r in t) == list(range(1, 16))
            for t in tracks.values()
        ),
        "Incomplete tracks",
    )
    qc = {}
    for name in ("v7", "V8_quality", "V9_cluster", "V10", "V11"):
        qc[name] = dict(
            passed=sum(int(r[name]) for r in valid.values()),
            whole=sum(
                all(r["valid"] == "1" and r[name] == "1" for r in t)
                for t in tracks.values()
            ),
        )
    for version, file in (("V10", "full.csv"), ("V11", "before_after.csv")):
        saved = index(rows(version + "/" + file))
        check(saved.keys() == stages.keys(), version + " frame mismatch")
        check(
            all(
                float(saved[k]["after"]) == float(v[version]) for k, v in valid.items()
            ),
            version + " QC mismatch",
        )
    raw = {}
    for version, file, a, b in (
        ("V10", "benchmark.csv", "ok", "ok_new"),
        ("V11", "before_after.csv", "original", "top"),
    ):
        data = index([r for r in rows(version + "/" + file) if r[a] != ""])
        check(
            len(data) == 706
            and all(float(r[a]) == float(valid[k]["v7"]) for k, r in data.items()),
            version + " baseline mismatch",
        )
        if raw:
            check(data.keys() == raw["V10"].keys(), "Different targets")
        raw[version] = data
    motion = rows("V8_motion/audit.csv")
    return dict(
        qc_reference_assisted=dict(valid=len(valid), tracks=len(tracks), stages=qc),
        automatic_vehicle_top1={
            "V10": paired(raw["V10"].values(), "ok", "ok_new"),
            "V11": paired(raw["V11"].values(), "original", "top"),
        },
        automatic_moving_existing={
            "V8_greedy": paired(rows("V8_quality/target.csv"), "ok", "aggressive"),
            "V9_greedy": paired(rows("V9_cluster/ab.csv"), "before", "greedy"),
        },
        motion_fill_only=paired(
            [r for r in motion if r["valid"] == "1"], "base", "release"
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Regenerate the archived metrics file"
    )
    args = parser.parse_args()
    result = build()
    if args.write:
        REPORT.write_text(json.dumps(result, indent=2) + "\n")
    check(result == json.loads(REPORT.read_text()), "Stored summary differs")
    print(json.dumps(result))
