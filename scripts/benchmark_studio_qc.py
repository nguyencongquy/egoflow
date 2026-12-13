"""Paired replay through StudioService on private snapshots of a fresh QC demo."""

import argparse
import csv
from dataclasses import replace
from n1_02b.contract import box_lidar_to_global
from n1_02b.studio.boxes import serialize_box_for_frame
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from egoflow_lidar.runtime import cloud, geom
from egoflow_lidar.policy import support, half, local_xyz
from n1_02b.config import AppConfig
from n1_02b.independent_scorer import score_box_pair
from n1_02b.store import StudioStore
from n1_02b.service import StudioService


def evaluate(box, ref, scene, frame):
    if not box:
        return dict(
            engine="missing", passed=0, strict=0, tight=0, xyz="", yaw="", iou=""
        )
    score = score_box_pair(box, ref)
    strict = (
        score.xyz_err_m <= 0.30
        and score.yaw_err_deg <= 5
        and score.iou_3d
        >= (
            0.5
            if box.nuscenes_category.startswith(
                ("human", "vehicle.bicycle", "vehicle.motorcycle")
            )
            else 0.7
        )
    )
    gt = tuple(ref[k] for k in ("center_xyz", "size_wlh", "rotation_wxyz"))
    p = cloud(scene, frame, gt)
    x = geom(box)
    m, n = support(x, p), support(gt, p)
    q = local_xyz(p[m & n], x)
    tight = (
        len(q) > 0
        and len(q) >= 0.9 * max(m.sum(), n.sum())
        and max(np.r_[half(x) - q.max(0), half(x) + q.min(0)]) <= 0.10
    )
    return dict(
        engine=box.attributes.get("lidar_assist", box.method_used),
        passed=int(strict and tight),
        strict=int(strict),
        tight=int(tight),
        xyz=round(score.xyz_err_m, 5),
        yaw=round(score.yaw_err_deg, 5),
        iou=round(score.iou_3d, 5),
    )


def replay(root, c, labels, a, b, mode, flag):
    token, tid = c["scene_token"], c["track_id"]
    with TemporaryDirectory() as folder, patch.dict(
        os.environ, N1_LIDAR_ASSIST=str(flag)
    ):
        db = Path(folder) / "scratch.sqlite3"
        with sqlite3.connect(
            (root / "demo_database/verified.sqlite3").as_uri() + "?mode=ro", uri=True
        ) as src, sqlite3.connect(db) as dest:
            src.backup(dest)
        src.close()
        dest.close()
        s = StudioStore(db)
        svc = StudioService(s, AppConfig(db_path=db))
        frames = s.list_frames(token)
        seed = s.list_track_boxes(token, tid)
        if (
            len(seed) != 1
            or seed[0].frame_index != c["range"][0]
            or not seed[0].attributes.get("research_seed")
        ):
            raise ValueError("Expected a freshly prepared guide database")
        if flag and not s.get_scene(token).curve_mode == "auto":
            raise ValueError("Expected Auto mode")
        end = b if mode == "interval" else a + 1
        for i in (a, end):
            if i == c["range"][0]:
                continue
            svc.upsert_box(
                token,
                dict(
                    actor="benchmark",
                    role="admin",
                    base_revision=s.get_scene(token).revision,
                    frame_index=i,
                    track_id=tid,
                    nuscenes_category=c["category"],
                    frame="global",
                    **labels[str(i)],
                    auto_extrapolate=mode != "interval" and i == end
                ),
            )
        boxes = {x.frame_index: x for x in s.list_track_boxes(token, tid)}
        for i in (a, end):
            assert (
                boxes[i].source == "keyframe"
                and score_box_pair(boxes[i], labels[str(i)]).iou_3d > 0.99999
            )
        assert not any(i in boxes for lo, hi in c["outside"] for i in range(lo, hi + 1))
        targets = (
            range(a + 1, b)
            if mode == "interval"
            else range(end + 1, min(b, end + 1) + 1)
        )
        if mode == "preview" and flag:
            i = end + 1
            box = boxes[i]
            data = serialize_box_for_frame(box, frames[i])
            revision = s.get_scene(token).revision
            fit = svc.lidar_fit_preview(
                token,
                dict(
                    frame_index=i,
                    track_id=tid,
                    track_scan=True,
                    nuscenes_category=c["category"],
                    center_xyz=data["center_lidar_xyz"],
                    size_wlh=data["size_wlh"],
                    rotation_wxyz=data["rotation_lidar_wxyz"],
                ),
            )
            assert revision == s.get_scene(token).revision
            if fit["accepted"]:
                center, q = box_lidar_to_global(
                    fit["center"],
                    fit["rotation"],
                    frames[i].lidar_calib,
                    frames[i].lidar_ego_pose,
                )
                boxes[i] = replace(
                    box,
                    center_xyz=center,
                    rotation_wxyz=q,
                    size_wlh=fit["size"],
                    attributes={"lidar_assist": fit["reason"]},
                )
        scores = {
            i: evaluate(boxes.get(i), labels[str(i)], s.get_scene(token), frames[i])
            for i in targets
            if labels.get(str(i), {}).get("center_xyz")
            and (
                mode == "interval"
                or frames[i].timestamp_us - frames[end].timestamp_us <= 2000000
            )
        }
        if mode == "interval" and flag:
            hint = svc.suggest_review(token, tid, end)
            if hint.get("engine") == "v7_review":
                assert a < hint["frame_index"] < end
        s.close()
        return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    root = args.demo.resolve()
    cases = json.loads((root / "scenarios/catalog.json").read_text(encoding="utf-8"))["cases"]
    cases = [case for case in cases if case.get("reference_source") == "lidar_qc"]
    labels = json.loads(
        (
            Path(__file__).resolve().parents[1] / "research/yaw_qc/labels.json"
        ).read_text(encoding="utf-8")
    )
    assert len(cases) == 8
    rows = []
    for mode in ("interval", "forecast", "preview"):
        for c in cases:
            cid = c["id"]
            spans = [(0, 2), (8, 13)] if cid == "05" else [c["range"]]
            for a, b in spans:
                if cid == "04" and mode != "interval":
                    a = 25
                old, new = [replay(root, c, labels[cid], a, b, mode, f) for f in (0, 1)]
                assert old.keys() == new.keys()
                for i in old:
                    row = dict(task=mode, case=cid, start=a, frame=i)
                    for name, trial in (("before", old), ("after", new)):
                        row.update({name + "_" + k: v for k, v in trial[i].items()})
                    rows.append(row)
                print(
                    mode,
                    cid,
                    a,
                    len(new),
                    [
                        (
                            sum(v["strict"] for v in t.values()),
                            sum(v["tight"] for v in t.values()),
                        )
                        for t in (old, new)
                    ],
                    set(v["engine"] for v in new.values()),
                )
    with args.csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
