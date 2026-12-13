"""Comprehensive WP3 tests: Studio workflow, schema v2, edit isolation, 100-track scale, batch review, and lossless round-trip."""

from __future__ import annotations

from contextlib import ExitStack

import ast
import contextlib
import gzip
import http.client
import io
import json
import math
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from tests import REPO_ROOT
from n1_02b.cli import main as cli_main
from n1_02b.config import load_config
from n1_02b.contract import quat_from_yaw
from n1_02b.io_formats import (
    ingest_nuscenes_into_store,
    reimport_export_into_store,
)
from n1_02b.metrics import box_3d_iou
from n1_02b.production_contract import CONTRACT_VERSION
from n1_02b.propagate import SUPPORTED_CURVE_MODES, compute_track_interpolation
from n1_02b.quality import run_auto_qc
from n1_02b.server import create_server
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from tests.fixtures.shared_contract_fixture import (
    ALL_23_NUSCENES_CATEGORIES,
    build_100_track_fixture,
    build_acceptance_16f_fixture,
)


class TestWP3StudioWorkflowAndRoundTrip(unittest.TestCase):
    def test_schema_v1_to_v2_migration_preserves_existing_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            db_path = Path(tmp) / "legacy_v1.sqlite3"
            conn = sqlite3.connect(str(db_path))
            conn.executescript(
                """
                CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                INSERT INTO schema_meta VALUES ('schema_version', '1');
                CREATE TABLE batches (
                    batch_id TEXT PRIMARY KEY, name TEXT NOT NULL, source_type TEXT NOT NULL,
                    source_path TEXT NOT NULL, created_at_utc TEXT NOT NULL
                );
                CREATE TABLE scenes (
                    scene_token TEXT PRIMARY KEY, batch_id TEXT NOT NULL, name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '', frame_count INTEGER NOT NULL, status TEXT NOT NULL,
                    assignee TEXT, reviewer TEXT, priority INTEGER NOT NULL DEFAULT 2, revision INTEGER NOT NULL DEFAULT 1,
                    rework_count INTEGER NOT NULL DEFAULT 0, auto_interpolate INTEGER NOT NULL DEFAULT 1,
                    curve_mode TEXT NOT NULL DEFAULT 'auto', dataroot TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL, updated_at_utc TEXT NOT NULL,
                    submitted_at_utc TEXT, approved_at_utc TEXT, exported_at_utc TEXT
                );
                CREATE TABLE frames (
                    scene_token TEXT NOT NULL, sample_token TEXT NOT NULL, frame_index INTEGER NOT NULL,
                    timestamp_us INTEGER NOT NULL, lidar_filename TEXT NOT NULL, lidar_calib_json TEXT NOT NULL,
                    lidar_ego_pose_json TEXT NOT NULL, cameras_json TEXT NOT NULL DEFAULT '{}',
                    PRIMARY KEY (scene_token, sample_token), UNIQUE (scene_token, frame_index)
                );
                CREATE TABLE boxes (
                    box_id INTEGER PRIMARY KEY AUTOINCREMENT, scene_token TEXT NOT NULL, sample_token TEXT NOT NULL,
                    frame_index INTEGER NOT NULL, timestamp_us INTEGER NOT NULL, track_id TEXT NOT NULL,
                    class_name TEXT NOT NULL, nuscenes_category TEXT NOT NULL, source TEXT NOT NULL,
                    method_used TEXT NOT NULL DEFAULT 'manual',
                    center_x REAL NOT NULL, center_y REAL NOT NULL, center_z REAL NOT NULL,
                    size_w REAL NOT NULL, size_l REAL NOT NULL, size_h REAL NOT NULL,
                    rot_w REAL NOT NULL, rot_x REAL NOT NULL, rot_y REAL NOT NULL, rot_z REAL NOT NULL,
                    score REAL, attributes_json TEXT NOT NULL DEFAULT '{}',
                    source_anchors_json TEXT NOT NULL DEFAULT '[]',
                    updated_by TEXT NOT NULL DEFAULT 'system', updated_at_utc TEXT NOT NULL,
                    UNIQUE (scene_token, sample_token, track_id)
                );
                CREATE TABLE qa_issues (
                    issue_id INTEGER PRIMARY KEY AUTOINCREMENT, scene_token TEXT NOT NULL, frame_index INTEGER NOT NULL,
                    sample_token TEXT NOT NULL, track_id TEXT, issue_type TEXT NOT NULL, severity TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open', comment TEXT NOT NULL, pin_lidar_x REAL, pin_lidar_y REAL,
                    created_by TEXT NOT NULL, created_at_utc TEXT NOT NULL,
                    resolved_by TEXT, resolved_at_utc TEXT, resolution_note TEXT
                );
                CREATE TABLE audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, scene_token TEXT NOT NULL, revision INTEGER NOT NULL,
                    role TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, frame_index INTEGER, track_id TEXT,
                    summary TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}', timestamp_utc TEXT NOT NULL
                );
                CREATE TABLE undo_snapshots (
                    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT, scene_token TEXT NOT NULL,
                    revision_before INTEGER NOT NULL, revision_after INTEGER NOT NULL, action TEXT NOT NULL,
                    track_ids_json TEXT NOT NULL, boxes_before_json TEXT NOT NULL, created_at_utc TEXT NOT NULL
                );
                CREATE TABLE exports (
                    export_id TEXT PRIMARY KEY, scene_token TEXT, batch_id TEXT, format TEXT NOT NULL,
                    scene_revision INTEGER, box_count INTEGER NOT NULL, track_count INTEGER NOT NULL,
                    sha256 TEXT NOT NULL, exported_by TEXT NOT NULL, created_at_utc TEXT NOT NULL
                );
                INSERT INTO batches VALUES ('b1', 'Legacy', 'nuscenes', '/tmp', '2026-01-01T00:00:00.000Z');
                INSERT INTO scenes(scene_token, batch_id, name, frame_count, status, dataroot, created_at_utc, updated_at_utc)
                VALUES ('sc1', 'b1', 'legacy-scene', 1, 'in_labeling', '/tmp', '2026-01-01T00:00:00.000Z', '2026-01-01T00:00:00.000Z');
                INSERT INTO frames VALUES ('sc1', 'smp0', 0, 1000000, '', '{"translation":[0,0,0],"rotation":[1,0,0,0]}', '{"translation":[0,0,0],"rotation":[1,0,0,0]}', '{}');
                INSERT INTO boxes(scene_token, sample_token, frame_index, timestamp_us, track_id, class_name, nuscenes_category, source, method_used, center_x, center_y, center_z, size_w, size_l, size_h, rot_w, rot_x, rot_y, rot_z, attributes_json, updated_at_utc)
                VALUES ('sc1', 'smp0', 0, 1000000, 'car-001', 'car', 'vehicle.car', 'keyframe', 'manual', 10, 2, 0.8, 1.9, 4.6, 1.7, 1, 0, 0, 0, '{"occlusion":"partial"}', '2026-01-01T00:00:00.000Z');
                """
            )
            conn.commit()
            conn.close()

            store = StudioStore(db_path)
            resources.callback(store.close)
            self.assertEqual(store.get_schema_version(), "2")

            box = store.get_box("sc1", 0, "car-001")
            assert box is not None
            self.assertEqual(box.review_state, "confirmed")
            self.assertEqual(box.granularity, "fine_confirmed")
            self.assertFalse(box.needs_categorization)
            self.assertEqual(box.visibility, "partial")

            # New v2 tables operational immediately
            ab = store.upsert_absence_interval(
                scene_token="sc1", track_id="car-001", start_frame=0, end_frame=0, reason="occluded"
            )
            self.assertEqual(len(store.list_absence_intervals("sc1")), 1)
            self.assertEqual(ab.reason, "occluded")

            led = store.record_import_ledger(
                scene_token="sc1",
                prediction_version_id="ver123",
                model_id="m1",
                checkpoint_sha256="abc",
                input_sha256="def",
                taxonomy_version="v1",
                imported_count=5,
            )
            self.assertEqual(store.get_import_ledger_entry("sc1", "ver123"), led)

    def test_wp3_acceptance_16f_sequence_isolation_absence_reid_batch_undo_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            fix = build_acceptance_16f_fixture(root / "accept")
            db_path = root / "studio.sqlite3"
            cfg = load_config(db_path=db_path)
            store = StudioStore(db_path)
            svc = StudioService(store, cfg)
            resources.callback(svc.close)

            ing = svc.ingest_nuscenes(fix["dataroot"], version=fix["version"])
            self.assertEqual(len(ing["ingested"]), 1)
            token = fix["scene_token"]
            sc = store.get_scene(token)
            assert sc is not None
            # Default curve_mode MUST remain "auto"
            self.assertEqual(sc.curve_mode, "auto")

            # Confirm car-001 anchors at F1 & F16 -> auto-interpolates F2..F15
            rev = sc.revision
            car_boxes_ref = [b for b in fix["canonical_boxes"] if b.track_id == "car-001"]
            car_f1 = next(b for b in car_boxes_ref if b.frame_index == 1)
            car_f16 = next(b for b in car_boxes_ref if b.frame_index == 16)
            for b in (car_f1, car_f16):
                rev = svc.upsert_box(
                    token,
                    {
                        "base_revision": rev,
                        "frame_index": b.frame_index,
                        "track_id": "car-001",
                        "nuscenes_category": "vehicle.car",
                        "frame": "global",
                        "center_xyz": list(b.center_xyz),
                        "size_wlh": list(b.size_wlh),
                        "rotation_wxyz": list(b.rotation_wxyz),
                        "actor": "an",
                    },
                )["revision"]
            self.assertEqual(len(store.list_track_boxes(token, "car-001")), 16)

            # Confirm moto-001 anchors at F2 & F10 -> auto-interpolates F3..F9
            moto_ref = [b for b in fix["canonical_boxes"] if b.track_id == "moto-001"]
            for fidx in (2, 10):
                mb = next(b for b in moto_ref if b.frame_index == fidx)
                rev = svc.upsert_box(
                    token,
                    {
                        "base_revision": rev,
                        "frame_index": mb.frame_index,
                        "track_id": "moto-001",
                        "nuscenes_category": "vehicle.motorcycle",
                        "frame": "global",
                        "center_xyz": list(mb.center_xyz),
                        "size_wlh": list(mb.size_wlh),
                        "rotation_wxyz": list(mb.rotation_wxyz),
                        "actor": "an",
                    },
                )["revision"]
            self.assertEqual(len(store.list_track_boxes(token, "moto-001")), 9)

            # Add crossing same-class cars (car-cross-A, car-cross-B) F0..F16
            for tid in ("car-cross-A", "car-cross-B"):
                cb_list = [b for b in fix["canonical_boxes"] if b.track_id == tid]
                for fidx in (0, 16):
                    cb = next(b for b in cb_list if b.frame_index == fidx)
                    rev = svc.upsert_box(
                        token,
                        {
                            "base_revision": rev,
                            "frame_index": cb.frame_index,
                            "track_id": tid,
                            "nuscenes_category": "vehicle.car",
                            "frame": "global",
                            "center_xyz": list(cb.center_xyz),
                            "size_wlh": list(cb.size_wlh),
                            "rotation_wxyz": list(cb.rotation_wxyz),
                            "actor": "an",
                        },
                    )["revision"]

            # Add ped-occ-001 anchors at F2, F5, F8, F12 and mark temporary occlusion F6..F7
            ped_ref = [b for b in fix["canonical_boxes"] if b.track_id == "ped-occ-001"]
            for fidx in (2, 5, 8, 12):
                pb = next(b for b in ped_ref if b.frame_index == fidx)
                rev = svc.upsert_box(
                    token,
                    {
                        "base_revision": rev,
                        "frame_index": pb.frame_index,
                        "track_id": "ped-occ-001",
                        "nuscenes_category": "human.pedestrian.adult",
                        "frame": "global",
                        "center_xyz": list(pb.center_xyz),
                        "size_wlh": list(pb.size_wlh),
                        "rotation_wxyz": list(pb.rotation_wxyz),
                        "visibility": pb.visibility,
                        "actor": "an",
                    },
                )["revision"]
            abs_res = svc.apply_track_op(
                token,
                {
                    "op": "mark_absence",
                    "track_id": "ped-occ-001",
                    "start_frame": 6,
                    "end_frame": 7,
                    "reason": "temporary_occlusion",
                    "base_revision": rev,
                    "actor": "an",
                },
            )
            rev = abs_res["revision"]
            # Absence interval strictly prevents interpolation across F6..F7!
            ped_frames = [b.frame_index for b in store.list_track_boxes(token, "ped-occ-001")]
            self.assertNotIn(6, ped_frames)
            self.assertNotIn(7, ped_frames)
            self.assertEqual(ped_frames, [2, 3, 4, 5, 8, 9, 10, 11, 12])

            # Undo mark_absence restores absence removal, then re-apply mark_absence
            rev = svc.undo(token, {"base_revision": rev, "actor": "an"})["revision"]
            self.assertEqual(len(store.list_absence_intervals(token, track_id="ped-occ-001")), 0)
            rev = svc.apply_track_op(
                token,
                {
                    "op": "mark_absence",
                    "track_id": "ped-occ-001",
                    "start_frame": 6,
                    "end_frame": 7,
                    "reason": "temporary_occlusion",
                    "base_revision": rev,
                    "actor": "an",
                },
            )["revision"]
            self.assertEqual(len(store.list_absence_intervals(token, track_id="ped-occ-001")), 1)

            # Discover intermediate object appearing ONLY between car endpoints (bike-mid-001 at F5..F9)!
            disc_res = svc.apply_track_op(
                token,
                {
                    "op": "discover_intermediate",
                    "frame_indices": [5, 6, 7, 8, 9],
                    "base_revision": rev,
                    "actor": "an",
                },
            )
            rev = disc_res["revision"]
            self.assertGreater(disc_res["discovered_boxes"], 0)
            self.assertGreater(len(disc_res["discovered_tracks"]), 0)
            disc_tid = disc_res["discovered_tracks"][0]
            disc_boxes = store.list_track_boxes(token, disc_tid)
            self.assertTrue(all(b.needs_categorization for b in disc_boxes))
            self.assertTrue(all(b.granularity == "class_agnostic" for b in disc_boxes))

            # EDIT ISOLATION CHECK: snapshot EVERY car-001 box before editing moto-001!
            car_before = [b.to_snapshot_dict() for b in store.list_track_boxes(token, "car-001")]
            moto_f2_orig = store.get_box(token, 2, "moto-001")
            assert moto_f2_orig is not None
            moto_f5_before = store.get_box(token, 5, "moto-001")
            assert moto_f5_before is not None

            rev = svc.upsert_box(
                token,
                {
                    "base_revision": rev,
                    "frame_index": 2,
                    "track_id": "moto-001",
                    "nuscenes_category": "vehicle.motorcycle",
                    "frame": "global",
                    "center_xyz": [
                        moto_f2_orig.center_xyz[0] + 0.45,
                        moto_f2_orig.center_xyz[1] - 0.25,
                        moto_f2_orig.center_xyz[2],
                    ],
                    "size_wlh": list(moto_f2_orig.size_wlh),
                    "rotation_wxyz": list(quat_from_yaw(0.22)),
                    "actor": "an",
                },
            )["revision"]

            # Moto F5 updated, while EVERY car-001 box is bit-for-bit identical!
            moto_f5_after = store.get_box(token, 5, "moto-001")
            assert moto_f5_after is not None
            self.assertNotEqual(moto_f5_before.center_xyz, moto_f5_after.center_xyz)
            car_after = [b.to_snapshot_dict() for b in store.list_track_boxes(token, "car-001")]
            self.assertEqual(car_before, car_after)

            # Scoped recomputation check: add middle anchor on car-001 at F8, then edit F1 -> F9..F15 untouched!
            car_f8 = store.get_box(token, 8, "car-001")
            assert car_f8 is not None
            rev = svc.upsert_box(
                token,
                {
                    "base_revision": rev,
                    "frame_index": 8,
                    "track_id": "car-001",
                    "nuscenes_category": "vehicle.car",
                    "frame": "global",
                    "center_xyz": list(car_f8.center_xyz),
                    "size_wlh": list(car_f8.size_wlh),
                    "rotation_wxyz": list(car_f8.rotation_wxyz),
                    "actor": "an",
                },
            )["revision"]
            right_half_before = [
                b.to_snapshot_dict()
                for b in store.list_track_boxes(token, "car-001")
                if b.frame_index >= 8
            ]
            rev = svc.upsert_box(
                token,
                {
                    "base_revision": rev,
                    "frame_index": 1,
                    "track_id": "car-001",
                    "nuscenes_category": "vehicle.car",
                    "frame": "global",
                    "center_xyz": [car_f1.center_xyz[0] + 0.15, car_f1.center_xyz[1], car_f1.center_xyz[2]],
                    "size_wlh": list(car_f1.size_wlh),
                    "rotation_wxyz": list(car_f1.rotation_wxyz),
                    "actor": "an",
                },
            )["revision"]
            right_half_after = [
                b.to_snapshot_dict()
                for b in store.list_track_boxes(token, "car-001")
                if b.frame_index >= 8
            ]
            self.assertEqual(right_half_before, right_half_after)

            # Verify all 6 curve modes execute cleanly via compute_track_interpolation
            frames = store.list_frames(token)
            car_tboxes = store.list_track_boxes(token, "car-001")
            for mode in SUPPORTED_CURVE_MODES:
                ups, _dels = compute_track_interpolation(frames, car_tboxes, curve_mode=mode)
                self.assertEqual(len(ups), 13, f"Mode {mode} failed to produce 13 interior frames")

            # Verify segments risk ranking & crossing Re-ID candidates
            segs_res = svc.get_scene_segments(token)
            segs = segs_res["segments"]
            self.assertGreater(len(segs), 0)
            risk_scores = [s["risk_score"] for s in segs]
            self.assertEqual(risk_scores, sorted(risk_scores, reverse=True))
            # Crossing same-class cars flagged as Re-ID candidate near F8
            cross_cands = [
                c for c in segs_res["reid_candidates"]
                if {c["track_id"], c["target_track_id"]} == {"car-cross-A", "car-cross-B"}
            ]
            self.assertEqual(len(cross_cands), 1)
            # Resolve crossing ambiguity as keep_separate
            rev = svc.apply_track_op(
                token,
                {
                    "op": "resolve_reid",
                    "track_id": "car-cross-A",
                    "target_track_id": "car-cross-B",
                    "action": "keep_separate",
                    "base_revision": rev,
                    "actor": "an",
                },
            )["revision"]
            segs_after_reid = svc.get_scene_segments(token)
            self.assertFalse(
                any(
                    {c["track_id"], c["target_track_id"]} == {"car-cross-A", "car-cross-B"}
                    for c in segs_after_reid["reid_candidates"]
                )
            )

            # Accept reviewed segment on moto-001 (F2..F10)
            rev = svc.apply_track_op(
                token,
                {
                    "op": "accept_segment",
                    "track_id": "moto-001",
                    "start_frame": 2,
                    "end_frame": 10,
                    "base_revision": rev,
                    "actor": "an",
                },
            )["revision"]
            moto_boxes = store.list_track_boxes(token, "moto-001")
            for mb in moto_boxes:
                if mb.frame_index in (2, 10):
                    self.assertEqual(mb.source, "keyframe")
                    self.assertEqual(mb.review_state, "confirmed")
                else:
                    self.assertEqual(mb.review_state, "reviewed_accepted")

            # Scoped Batch Approval: preview -> commit -> undo -> commit -> reload persistence!
            status_before_batch = store.get_scene(token).status
            car_f1_geom_before = store.get_box(token, 1, "car-001").center_xyz
            ped_before = [b.to_snapshot_dict() for b in store.list_track_boxes(token, "ped-occ-001")]

            preview = svc.batch_review_segments(
                token,
                {
                    "preview": True,
                    "action": "approve",
                    "class_names": ["vehicle.car"],
                    "track_ids": ["car-001"],
                    "max_risk_score": 1.0,
                    "actor": "an",
                },
            )
            self.assertTrue(preview["preview"])
            self.assertEqual(preview["affected_track_ids"], ["car-001"])
            self.assertEqual(preview["affected_box_count"], 13)
            self.assertEqual(preview["preserved_keyframe_count"], 3)
            # Dry-run must NOT mutate revision or boxes!
            self.assertEqual(store.get_scene(token).revision, rev)
            self.assertEqual(store.get_box(token, 2, "car-001").review_state, "unreviewed_draft")

            # Commit batch approval
            commit1 = svc.batch_review_segments(
                token,
                {
                    "preview": False,
                    "action": "approve",
                    "class_names": ["vehicle.car"],
                    "track_ids": ["car-001"],
                    "max_risk_score": 1.0,
                    "base_revision": rev,
                    "actor": "an",
                },
            )
            rev = commit1["revision"]
            self.assertEqual(commit1["status"], status_before_batch)
            self.assertEqual(store.get_box(token, 2, "car-001").review_state, "reviewed_accepted")
            self.assertEqual(store.get_box(token, 1, "car-001").center_xyz, car_f1_geom_before)
            self.assertEqual(store.get_box(token, 1, "car-001").review_state, "confirmed")
            # Non-matching track ped-occ-001 untouched!
            self.assertEqual(
                [b.to_snapshot_dict() for b in store.list_track_boxes(token, "ped-occ-001")],
                ped_before,
            )

            # Undo batch approval
            rev = svc.undo(token, {"base_revision": rev, "actor": "an"})["revision"]
            self.assertEqual(store.get_box(token, 2, "car-001").review_state, "unreviewed_draft")

            # Commit again and verify reload persistence across DB close/reopen
            commit2 = svc.batch_review_segments(
                token,
                {
                    "preview": False,
                    "action": "approve",
                    "class_names": ["vehicle.car"],
                    "track_ids": ["car-001"],
                    "max_risk_score": 1.0,
                    "base_revision": rev,
                    "actor": "an",
                },
            )
            rev = commit2["revision"]
            svc.close()

            store2 = StudioStore(db_path)
            svc2 = StudioService(store2, load_config(db_path=db_path))
            resources.callback(svc2.close)
            reloaded_scene = svc2.get_scene(token)
            self.assertEqual(reloaded_scene["scene"]["status"], status_before_batch)
            self.assertEqual(reloaded_scene["scene"]["revision"], rev)
            self.assertEqual(store2.get_box(token, 2, "car-001").review_state, "reviewed_accepted")
            self.assertEqual(store2.get_box(token, 1, "car-001").review_state, "confirmed")
            self.assertEqual(len(reloaded_scene["absence_intervals"]), 1)

    def test_100_track_fixture_counts_class_filtering_risk_review_and_edit_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            fix = build_100_track_fixture(root / "scale100")
            db_path = root / "scale100.sqlite3"
            store = StudioStore(db_path)
            svc = StudioService(store, load_config(db_path=db_path))
            resources.callback(svc.close)

            svc.ingest_nuscenes(fix["dataroot"], version=fix["version"])
            pre_raw = json.loads(Path(fix["prelabels_path"]).read_text(encoding="utf-8"))
            imp = svc.import_prelabels(None, {"prelabels": pre_raw, "mode": "merge"})
            self.assertEqual(imp["imported"], fix["box_count"])

            token = fix["scene_token"]
            scene_detail = svc.get_scene(token)
            self.assertEqual(len(scene_detail["tracks"]), 100)
            self.assertEqual(sum(scene_detail["class_counts_scene"].values()), 100)

            # Verify ALL 23 native + coarse ('pedestrian', 'bus') + class-agnostic + custom unknown preserved!
            present_cats = set(scene_detail["class_counts_scene"].keys())
            for cat in ALL_23_NUSCENES_CATEGORIES:
                self.assertIn(cat, present_cats, f"Missing native category {cat}")
            for extra in ("pedestrian", "bus", "proposal.class_agnostic", "custom.autonomous_delivery_bot"):
                self.assertIn(extra, present_cats, f"Missing non-native category {extra}")

            # Verify visible-per-frame != unique scene tracks (F0 has 70 visible; F2 has 100 visible)
            f0 = svc.get_frame(token, 0, include_points=False)
            self.assertEqual(f0["visible_box_count"], 70)
            self.assertEqual(f0["unique_scene_track_count"], 100)
            self.assertEqual(sum(f0["visible_counts_frame"].values()), 70)
            f2 = svc.get_frame(token, 2, include_points=False)
            self.assertEqual(f2["visible_box_count"], 100)
            self.assertEqual(f2["unique_scene_track_count"], 100)

            # Risk-ranked segments sorted descending; class-agnostic proposals flagged needs_categorization
            seg_res = svc.get_scene_segments(token)
            self.assertEqual(len(seg_res["segments"]), 100)
            risks = [s["risk_score"] for s in seg_res["segments"]]
            self.assertEqual(risks, sorted(risks, reverse=True))
            self.assertGreater(seg_res["summary"]["needs_categorization_segments"], 0)

            # Edit isolation across 100 tracks: edit trk-001 at F0 -> other 99 tracks bit-for-bit identical!
            others_before = [
                b.to_snapshot_dict()
                for b in store.list_boxes(token)
                if b.track_id != "trk-001"
            ]
            t1_f0 = store.get_box(token, 0, "trk-001")
            assert t1_f0 is not None
            svc.upsert_box(
                token,
                {
                    "base_revision": scene_detail["scene"]["revision"],
                    "frame_index": 0,
                    "track_id": "trk-001",
                    "nuscenes_category": t1_f0.nuscenes_category,
                    "frame": "global",
                    "center_xyz": [t1_f0.center_xyz[0] + 0.5, t1_f0.center_xyz[1], t1_f0.center_xyz[2]],
                    "size_wlh": list(t1_f0.size_wlh),
                    "rotation_wxyz": list(t1_f0.rotation_wxyz),
                    "actor": "an",
                },
            )
            others_after = [
                b.to_snapshot_dict()
                for b in store.list_boxes(token)
                if b.track_id != "trk-001"
            ]
            self.assertEqual(others_before, others_after)

    def test_clean_db_export_reimport_roundtrip_all_categories_and_exact_geometry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            fix = build_100_track_fixture(root / "rt_src")
            src_db = root / "src.sqlite3"
            store = StudioStore(src_db)
            svc = StudioService(store, load_config(db_path=src_db))
            resources.callback(svc.close)

            svc.ingest_nuscenes(fix["dataroot"], version=fix["version"])
            pre_raw = json.loads(Path(fix["prelabels_path"]).read_text(encoding="utf-8"))
            svc.import_prelabels(None, {"prelabels": pre_raw, "mode": "merge"})
            token = fix["scene_token"]
            rev = store.get_scene(token).revision

            # Upsert a high-precision human anchor (12+ decimals), mark an absence interval, set unknown visibility, and accept a segment
            hp_center = (14.123456789123, -7.987654321987, 0.876543219876)
            hp_size = (1.912345678912, 4.634567891234, 1.723456789123)
            hp_rot = quat_from_yaw(0.734567891234)
            rev = svc.upsert_box(
                token,
                {
                    "base_revision": rev,
                    "frame_index": 0,
                    "track_id": "hp-custom-001",
                    "nuscenes_category": "custom.autonomous_delivery_bot",
                    "frame": "global",
                    "center_xyz": list(hp_center),
                    "size_wlh": list(hp_size),
                    "rotation_wxyz": list(hp_rot),
                    "visibility": "unknown",
                    "actor": "an",
                },
            )["revision"]
            rev = svc.apply_track_op(
                token,
                {
                    "op": "mark_absence",
                    "track_id": "trk-001",
                    "start_frame": 2,
                    "end_frame": 3,
                    "reason": "temporary_occlusion",
                    "note": "Behind bus",
                    "base_revision": rev,
                    "actor": "an",
                },
            )["revision"]
            rev = svc.apply_track_op(
                token,
                {
                    "op": "accept_segment",
                    "track_id": "trk-002",
                    "start_frame": 0,
                    "end_frame": 5,
                    "base_revision": rev,
                    "actor": "an",
                },
            )["revision"]

            orig_boxes = {(b.frame_index, b.track_id): b for b in store.list_boxes(token)}
            orig_absences = store.list_absence_intervals(token)

            for fmt in ("standard", "nuscenes"):
                export_payload, sha = svc.export_scene(token, fmt=fmt)
                self.assertEqual(export_payload["format_version"], "2.0")
                self.assertEqual(export_payload["contract_version"], CONTRACT_VERSION)
                self.assertTrue(len(sha) == 64)

                # Re-import into a brand-new CLEAN SQLite DB!
                clean_db = root / f"clean_{fmt}.sqlite3"
                export_file = root / f"export_{fmt}.json"
                export_file.write_text(json.dumps(export_payload), encoding="utf-8")

                if fmt == "standard":
                    # Test CLI import-export entrypoint on clean DB
                    with contextlib.redirect_stdout(io.StringIO()):
                        rc = cli_main(["import-export", "--file", str(export_file), "--db", str(clean_db)])
                    self.assertEqual(rc, 0)
                    clean_store = StudioStore(clean_db)
                    resources.callback(clean_store.close)
                else:
                    clean_store = StudioStore(clean_db)
                    resources.callback(clean_store.close)
                    rep = reimport_export_into_store(clean_store, export_payload, dataroot=fix["dataroot"])
                    self.assertEqual(rep["imported_boxes"], len(orig_boxes))

                re_boxes = {(b.frame_index, b.track_id): b for b in clean_store.list_boxes(token)}
                self.assertEqual(set(re_boxes.keys()), set(orig_boxes.keys()))

                for key, ob in orig_boxes.items():
                    rb = re_boxes[key]
                    self.assertEqual(rb.scene_token, ob.scene_token)
                    self.assertEqual(rb.sample_token, ob.sample_token)
                    self.assertEqual(rb.frame_index, ob.frame_index)
                    self.assertEqual(rb.timestamp_us, ob.timestamp_us)
                    self.assertEqual(rb.track_id, ob.track_id)
                    self.assertEqual(rb.class_name, ob.class_name)
                    self.assertEqual(rb.nuscenes_category, ob.nuscenes_category)
                    self.assertEqual(rb.granularity, ob.granularity)
                    self.assertEqual(rb.needs_categorization, ob.needs_categorization)
                    self.assertEqual(rb.source, ob.source)
                    self.assertEqual(rb.review_state, ob.review_state)
                    self.assertEqual(rb.visibility, ob.visibility)

                    # Full float precision (< 1e-9 diff) AND 3D IoU == 1.0!
                    for a, b_val in zip(ob.center_xyz, rb.center_xyz):
                        self.assertLess(abs(a - b_val), 1e-12)
                    for a, b_val in zip(ob.size_wlh, rb.size_wlh):
                        self.assertLess(abs(a - b_val), 1e-12)
                    for a, b_val in zip(ob.rotation_wxyz, rb.rotation_wxyz):
                        self.assertLess(abs(a - b_val), 1e-12)
                    iou3d = box_3d_iou(
                        ob.center_xyz, ob.size_wlh, ob.rotation_wxyz,
                        rb.center_xyz, rb.size_wlh, rb.rotation_wxyz,
                    )
                    self.assertAlmostEqual(iou3d, 1.0, places=9)

                re_abs = clean_store.list_absence_intervals(token)
                self.assertEqual(len(re_abs), len(orig_absences))
                self.assertEqual(re_abs[0].start_frame, 2)
                self.assertEqual(re_abs[0].end_frame, 3)
                self.assertEqual(re_abs[0].reason, "temporary_occlusion")

    def test_idempotent_double_import_detections_service_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            fix = build_acceptance_16f_fixture(root / "accept_det")
            db_path = root / "det.sqlite3"
            store = StudioStore(db_path)
            svc = StudioService(store, load_config(db_path=db_path))
            resources.callback(svc.close)

            svc.ingest_nuscenes(fix["dataroot"], version=fix["version"])
            token = fix["scene_token"]

            # Create a .json.gz nuScenes results file with both fine and coarse labels
            frames = store.list_frames(token)
            results_map = {
                frames[0].sample_token: [
                    {
                        "sample_token": frames[0].sample_token,
                        "translation": [20.0, 2.0, 0.85],
                        "size": [1.9, 4.6, 1.7],
                        "rotation": [1.0, 0.0, 0.0, 0.0],
                        "detection_name": "car",
                        "detection_score": 0.91,
                    },
                    {
                        "sample_token": frames[0].sample_token,
                        "translation": [15.0, -3.0, 0.90],
                        "size": [0.7, 0.7, 1.75],
                        "rotation": [1.0, 0.0, 0.0, 0.0],
                        "detection_name": "pedestrian",
                        "detection_score": 0.84,
                    },
                ]
            }
            det_gz = root / "dets_test.json.gz"
            with gzip.open(det_gz, "wt", encoding="utf-8") as fh:
                json.dump({"results": results_map}, fh)

            # 1st import via service
            r1 = svc.import_detections(
                token,
                {
                    "file": str(det_gz),
                    "model_id": "centerpoint_test",
                    "checkpoint_sha256": "deadbeef1234",
                    "min_score": 0.05,
                },
            )
            self.assertEqual(r1["imported"], 2)
            self.assertEqual(r1["idempotent_skips"], 0)
            count_after_1 = len(store.list_boxes(token))
            self.assertEqual(count_after_1, 2)

            # Verify coarse 'pedestrian' was NEVER promoted to human.pedestrian.adult!
            ped_box = next(b for b in store.list_boxes(token) if b.class_name == "pedestrian")
            self.assertEqual(ped_box.nuscenes_category, "pedestrian")
            self.assertEqual(ped_box.granularity, "detector_coarse")

            # 2nd import with identical file/model/checkpoint -> 0 duplicates, idempotent skip!
            r2 = svc.import_detections(
                token,
                {
                    "file": str(det_gz),
                    "model_id": "centerpoint_test",
                    "checkpoint_sha256": "deadbeef1234",
                    "min_score": 0.05,
                },
            )
            self.assertEqual(r2["imported"], 0)
            self.assertEqual(r2["duplicates_created"], 0)
            self.assertEqual(r2["idempotent_skips"], 1)
            self.assertEqual(len(store.list_boxes(token)), count_after_1)

            # 3rd import via CLI import-detections -> also 0 duplicates!
            svc.close()
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli_main(
                    [
                        "import-detections",
                        "--file",
                        str(det_gz),
                        "--model-id",
                        "centerpoint_test",
                        "--checkpoint-sha256",
                        "deadbeef1234",
                        "--db",
                        str(db_path),
                    ]
                )
            self.assertEqual(rc, 0)
            store_check = StudioStore(db_path)
            resources.callback(store_check.close)
            self.assertEqual(len(store_check.list_boxes(token)), count_after_1)

    def test_http_api_wp3_routes_qc_flags_and_missing_sensor_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            fix = build_acceptance_16f_fixture(root / "http_accept")
            # Remove one .pcd.bin file (F15) to verify coverage_gap_no_sensor reporting in API & QC!
            missing_pcd = Path(fix["dataroot"]) / "samples" / "LIDAR_TOP" / "fixture-acceptance-16f_F15.pcd.bin"
            missing_pcd.unlink()

            cfg = load_config(host="127.0.0.1", port=0, db_path=root / "http.sqlite3")
            server = create_server(cfg, quiet=True)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            resources.callback(lambda: (server.shutdown(), server.server_close(), t.join(timeout=3)))

            def req_json(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                try:
                    hdrs = {"X-Actor": "tester", "X-Role": "reviewer"}
                    raw = None
                    if body is not None:
                        raw = json.dumps(body).encode("utf-8")
                        hdrs["Content-Type"] = "application/json"
                    conn.request(method, path, body=raw, headers=hdrs)
                    resp = conn.getresponse()
                    return resp.status, json.loads(resp.read().decode("utf-8"))
                finally:
                    conn.close()

            st, ing = req_json(
                "POST",
                "/api/ingest/nuscenes",
                {"dataroot": fix["dataroot"], "version": fix["version"]},
            )
            self.assertEqual(st, 200)
            token = fix["scene_token"]

            # Import coarse pedestrian + class-agnostic + unknown visibility boxes
            st, _ = req_json(
                "POST",
                f"/api/scenes/{token}/prelabels",
                {
                    "mode": "merge",
                    "prelabels": [
                        {
                            "frame_index": 1,
                            "track_id": "coarse-ped",
                            "category_name": "pedestrian",
                            "frame": "global",
                            "center_xyz": [15.0, 2.0, 0.9],
                            "size_wlh": [0.7, 0.7, 1.7],
                            "rotation_wxyz": [1.0, 0.0, 0.0, 0.0],
                            "visibility": "unknown",
                        },
                        {
                            "frame_index": 2,
                            "track_id": "prop-unk",
                            "category_name": "proposal.class_agnostic",
                            "frame": "global",
                            "center_xyz": [22.0, -3.0, 0.8],
                            "size_wlh": [1.2, 1.8, 1.4],
                            "rotation_wxyz": [1.0, 0.0, 0.0, 0.0],
                        },
                    ],
                },
            )
            self.assertEqual(st, 200)

            # Check GET /api/scenes/{token} enriched metadata
            st, sc_data = req_json("GET", f"/api/scenes/{token}")
            self.assertEqual(st, 200)
            self.assertIn(15, sc_data["missing_sensor_frames"])
            self.assertIn("elapsed_s", sc_data)
            self.assertIn("class_counts_scene", sc_data)
            self.assertIn("review_summary", sc_data)

            # Check GET /api/scenes/{token}/qc catches all 4 new WP3 QC warning codes
            st, qc_data = req_json("GET", f"/api/scenes/{token}/qc")
            self.assertEqual(st, 200)
            codes = {w["code"] for w in qc_data["warnings"]}
            self.assertIn("unknown_visibility", codes)
            self.assertIn("needs_categorization", codes)
            self.assertIn("unconfirmed_coarse_class", codes)
            self.assertIn("coverage_gap_no_sensor", codes)

            # Check GET /api/scenes/{token}/segments
            st, segs_data = req_json("GET", f"/api/scenes/{token}/segments")
            self.assertEqual(st, 200)
            self.assertEqual(len(segs_data["segments"]), 2)
            # Highest risk first: proposal.class_agnostic at top!
            self.assertEqual(segs_data["segments"][0]["track_id"], "prop-unk")

            # Check POST /api/scenes/{token}/segments/batch-review (preview & apply)
            st, prev = req_json(
                "POST",
                f"/api/scenes/{token}/segments/batch-review",
                {"preview": True, "action": "approve", "max_risk_score": 1.0},
            )
            self.assertEqual(st, 200)
            self.assertTrue(prev["preview"])
            # proposal.class_agnostic skipped by default during batch approve!
            self.assertEqual(prev["skipped_needs_categorization_count"], 1)
            self.assertEqual(prev["affected_track_ids"], [])
            self.assertEqual(len(prev["blocked_untrusted_segments"]), 2)

            rev = sc_data["scene"]["revision"]
            st, applied = req_json(
                "POST",
                f"/api/scenes/{token}/segments/batch-review",
                {"preview": False, "action": "approve", "max_risk_score": 1.0, "base_revision": rev},
            )
            self.assertEqual(st, 200)
            self.assertEqual(applied["affected_box_count"], 0)
            self.assertEqual(applied["revision"], rev)
            self.assertEqual(applied["blocked_untrusted_segments"], prev["blocked_untrusted_segments"])

            # Check POST /api/scenes/{token}/reimport works cleanly
            st, exp = req_json("GET", f"/api/scenes/{token}/export?format=standard")
            self.assertEqual(st, 200)
            st, reimp = req_json("POST", f"/api/scenes/{token}/reimport", {"export": exp["payload"]})
            self.assertEqual(st, 200)
            self.assertEqual(reimp["imported_boxes"], 2)

    def test_wp3_pure_stdlib_and_zero_gt_leakage_ast(self) -> None:
        pkg_dir = REPO_ROOT / "backend" / "n1_02b"
        forbidden_imports = {"numpy", "scipy", "sklearn", "torch", "mmdet3d", "cv2", "pandas"}
        forbidden_gt_tokens = ("sample_annotation.json", "instance.json", "ground_truth_store", "GroundTruthStore")
        wp3_runtime_files = (
            "store.py",
            "propagate.py",
            "quality.py",
            "service.py",
            "server.py",
            "cli.py",
            *(path.relative_to(pkg_dir) for path in sorted((pkg_dir / "studio").rglob("*.py"))),
        )
        for fname in wp3_runtime_files:
            src = (pkg_dir / fname).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=fname)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden_imports, f"Forbidden import {top} in {fname}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(top, forbidden_imports, f"Forbidden import {top} in {fname}")
            for bad in forbidden_gt_tokens:
                self.assertNotIn(bad, src, f"GT token {bad!r} leaked into runtime file {fname}")

    def test_real_sensor_backed_nuscenes_mini_workflow_and_idempotent_replay(self) -> None:
        mini_root = Path("data/nuscenes-mini")
        khoa_val_gz = Path(
            "artifacts/imports/n1_02b_production_ml_architecture_upgrade/n1_02b/experiments/ml_prelabel/results/mini_val_car_dets.json.gz"
        )
        if not (mini_root / "v1.0-mini" / "scene.json").is_file():
            self.skipTest("Local work/nuscenes-mini not present")

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            db_path = root / "mini_studio.sqlite3"
            store = StudioStore(db_path)
            svc = StudioService(store, load_config(db_path=db_path))
            resources.callback(svc.close)

            ing = svc.ingest_nuscenes(mini_root, version="v1.0-mini", scene_names=["scene-0103"])
            self.assertEqual(len(ing["ingested"]), 1)
            token = ing["ingested"][0]["scene_token"]

            sc_detail = svc.get_scene(token)
            self.assertEqual(sc_detail["scene"]["frame_count"], 40)
            self.assertEqual(sc_detail["missing_sensor_frames"], [])
            self.assertGreater(sc_detail["elapsed_s"], 15.0)

            f0 = svc.get_frame(token, 0, stride=4)
            self.assertTrue(f0["sensor_available"])
            self.assertGreater(len(f0["points_xyz"]), 1000)

            if khoa_val_gz.is_file():
                r1 = svc.import_detections(
                    token,
                    {
                        "file": str(khoa_val_gz),
                        "model_id": "centerpoint_voxel0075_nus",
                        "checkpoint_sha256": "657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0",
                        "min_score": 0.35,
                    },
                )
                self.assertGreater(r1["imported"], 0)
                cnt1 = len(store.list_boxes(token))
                # 2nd import is idempotent (0 duplicates)
                r2 = svc.import_detections(
                    token,
                    {
                        "file": str(khoa_val_gz),
                        "model_id": "centerpoint_voxel0075_nus",
                        "checkpoint_sha256": "657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0",
                        "min_score": 0.35,
                    },
                )
                self.assertEqual(r2["imported"], 0)
                self.assertEqual(r2["idempotent_skips"], 1)
                self.assertEqual(len(store.list_boxes(token)), cnt1)

                # Export and re-import into a clean DB verifying exact round-trip on real nuScenes scene
                exp_payload, _sha = svc.export_scene(token, fmt="standard")
                clean_store = StudioStore(root / "mini_clean.sqlite3")
                resources.callback(clean_store.close)
                re_res = reimport_export_into_store(clean_store, exp_payload, dataroot=mini_root)
                self.assertEqual(re_res["imported_boxes"], cnt1)
                self.assertEqual(re_res["frame_count"], 40)


if __name__ == "__main__":
    unittest.main()
