"""Tests for task workflow state machine, role guards, batch track ops, undo, and persistence."""

from __future__ import annotations

from contextlib import ExitStack

import math
from pathlib import Path
import tempfile
import unittest

from n1_02b.config import load_config
from n1_02b.contract import yaw_from_quat
from n1_02b.service import ConflictError, ForbiddenError, StudioService
from n1_02b.store import StudioStore


class TestWorkflowService(unittest.TestCase):
    def _setup_service(self, tmp: str) -> tuple[StudioService, str]:
        root = Path(tmp)
        db_path = root / "studio.sqlite3"
        cfg = load_config(db_path=db_path, sample_dir=root / "sample")
        store = StudioStore(db_path)
        svc = StudioService(store, cfg)
        svc.ingest_sample()
        sc = store.resolve_scene("sample-arterial-cruise")
        assert sc is not None
        return svc, sc.scene_token

    def test_direct_frame_jump_previews_then_confirms_one_track(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            svc, token = self._setup_service(tmp)
            resources.callback(svc.close)
            scene = svc.store.get_scene(token)
            revision = scene.revision
            tracks = ["car-001", "car-002", "car-003"]
            for i, track in enumerate(tracks):
                result = svc.upsert_box(token, {
                    "base_revision": revision, "frame_index": 0, "track_id": track,
                    "class_name": "car", "frame": "global", "center_xyz": [10 + 6 * i, i, 0.85],
                    "size_wlh": [1.8, 4.4 + i, 1.6], "yaw_deg": 170.0,
                })
                revision = result["revision"]

            response = svc.get_frame(token, 4, include_points=False)
            self.assertEqual(response["boxes"], [])
            self.assertEqual([box["track_id"] for box in response.get("previews", [])], tracks)
            self.assertEqual([box.frame_index for box in svc.store.list_boxes(token)], [0, 0, 0])
            self.assertEqual(svc.store.get_scene(token).revision, revision)
            preview = response["previews"][0]
            self.assertEqual(preview["source_anchors"], [0])
            self.assertEqual(preview["size_wlh"], [1.8, 4.4, 1.6])
            self.assertEqual(preview["center_xyz"], [10, 0, 0.85])
            self.assertFalse(preview["is_reviewed"])
            self.assertIsNone(preview["box_id"])

            result = svc.upsert_box(token, {
                "base_revision": revision, "frame_index": 4, "track_id": tracks[0],
                "class_name": "car", "frame": "global", "center_xyz": [14, 0, 0.85],
                "size_wlh": preview["size_wlh"], "yaw_deg": -170.0, "auto_extrapolate": True,
            })
            self.assertEqual(result["changed_frames"], list(range(1, 9)))
            after = svc.get_frame(token, 4, include_points=False)
            self.assertEqual([box["track_id"] for box in after["boxes"]], tracks[:1])
            self.assertEqual([box["track_id"] for box in after["previews"]], tracks[1:])
            self.assertEqual(after["boxes"][0]["review_state"], "confirmed")
            labels = svc.store.list_track_boxes(token, tracks[0])
            self.assertEqual([box.source for box in labels],
                             ["keyframe"] + ["interpolated"] * 3 + ["keyframe"] + ["propagated"] * 4)
            self.assertEqual([box.frame_index for box in labels], list(range(9)))
            for box in labels:
                self.assertAlmostEqual(box.center_xyz[0], 10 + box.frame_index)
                expected_yaw = 170 + 5 * box.frame_index
                actual_yaw = math.degrees(yaw_from_quat(box.rotation_wxyz))
                self.assertAlmostEqual((actual_yaw - expected_yaw + 180) % 360 - 180, 0.0)
            self.assertEqual([box.frame_index for box in svc.store.list_track_boxes(token, tracks[1])], [0])
            self.assertEqual([box.frame_index for box in svc.store.list_track_boxes(token, tracks[2])], [0])
            far = svc.get_frame(token, 9, include_points=False)
            self.assertEqual(far["boxes"], [])
            self.assertEqual([box["source_anchors"] for box in far["previews"]], [[4], [0], [0]])

            svc.delete_box(token, 4, tracks[0], base_revision=result["revision"])
            self.assertEqual([box.frame_index for box in svc.store.list_track_boxes(token, tracks[0])], [0])

    def test_full_workflow_lifecycle_locks_and_role_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            svc, token = self._setup_service(tmp)
            resources.callback(svc.close)

            sc = svc.store.get_scene(token)
            assert sc is not None
            self.assertEqual(sc.status, "todo")

            # Claim -> in_labeling
            res = svc.transition_workflow(
                token, {"action": "claim", "base_revision": sc.revision, "actor": "an", "role": "labeler"}
            )
            self.assertEqual(res["status"], "in_labeling")

            # Create keyframe at F0
            b_res = svc.upsert_box(
                token,
                {
                    "base_revision": res["revision"],
                    "frame_index": 0,
                    "track_id": "car-1",
                    "class_name": "car",
                    "frame": "lidar",
                    "center_xyz": [14.0, 0.0, 0.0],
                    "size_wlh": [1.9, 4.6, 1.7],
                    "yaw_deg": 0.0,
                    "actor": "an",
                    "role": "labeler",
                },
            )

            # Submit to QA -> in_qa
            sub = svc.transition_workflow(
                token, {"action": "submit_qa", "base_revision": b_res["revision"], "actor": "an", "role": "labeler"}
            )
            self.assertEqual(sub["status"], "in_qa")

            # Locked in in_qa -> edits fail with 409
            with self.assertRaises(ConflictError) as ctx:
                svc.upsert_box(
                    token,
                    {
                        "base_revision": sub["revision"],
                        "frame_index": 1,
                        "track_id": "car-1",
                        "class_name": "car",
                        "frame": "lidar",
                        "center_xyz": [15.0, 0.0, 0.0],
                        "yaw_deg": 0.0,
                    },
                )
            self.assertEqual(ctx.exception.code, "scene_locked_in_status")

            # Labeler cannot approve
            with self.assertRaises(ForbiddenError):
                svc.transition_workflow(
                    token, {"action": "approve", "base_revision": sub["revision"], "actor": "an", "role": "labeler"}
                )

            # Reviewer creates blocker issue, then cannot approve while blocker is open
            iss = svc.create_issue(
                token,
                {
                    "base_revision": sub["revision"],
                    "frame_index": 0,
                    "track_id": "car-1",
                    "issue_type": "box_fit",
                    "severity": "blocker",
                    "comment": "Tighten rear edge",
                    "actor": "binh",
                    "role": "reviewer",
                },
            )
            with self.assertRaises(ConflictError) as blk_ctx:
                svc.transition_workflow(
                    token, {"action": "approve", "base_revision": iss["revision"], "actor": "binh", "role": "reviewer"}
                )
            self.assertEqual(blk_ctx.exception.code, "open_blocker_issues")

            # Reviewer requests rework -> rework_count=1
            rw = svc.transition_workflow(
                token,
                {"action": "request_rework", "base_revision": iss["revision"], "actor": "binh", "role": "reviewer"},
            )
            self.assertEqual(rw["status"], "rework")
            self.assertEqual(rw["scene"]["rework_count"], 1)

            # Cannot resubmit while blocker open
            with self.assertRaises(ConflictError):
                svc.transition_workflow(
                    token, {"action": "submit_qa", "base_revision": rw["revision"], "actor": "an", "role": "labeler"}
                )

            # Fix box, resolve blocker, resubmit, approve, release
            fix = svc.upsert_box(
                token,
                {
                    "base_revision": rw["revision"],
                    "frame_index": 0,
                    "track_id": "car-1",
                    "class_name": "car",
                    "frame": "lidar",
                    "center_xyz": [14.2, 0.0, 0.0],
                    "size_wlh": [1.9, 4.5, 1.7],
                    "yaw_deg": 0.0,
                    "actor": "an",
                    "role": "labeler",
                },
            )
            res_iss = svc.update_issue(
                token,
                iss["issue"]["issue_id"],
                {"status": "resolved", "base_revision": fix["revision"], "actor": "an", "role": "labeler"},
            )
            sub2 = svc.transition_workflow(
                token, {"action": "submit_qa", "base_revision": res_iss["revision"], "actor": "an", "role": "labeler"}
            )
            app = svc.transition_workflow(
                token, {"action": "approve", "base_revision": sub2["revision"], "actor": "binh", "role": "reviewer"}
            )
            self.assertEqual(app["status"], "approved")

            rel = svc.release_scene(
                token, {"format": "standard", "base_revision": app["revision"], "actor": "binh", "role": "reviewer"}
            )
            self.assertEqual(rel["status"], "exported")
            self.assertTrue(rel["payload"]["release_ready"])

            # Reopen -> rework
            reop = svc.transition_workflow(
                token,
                {
                    "action": "reopen",
                    "base_revision": rel["revision"],
                    "reason": "Need extra frame",
                    "actor": "binh",
                    "role": "reviewer",
                },
            )
            self.assertEqual(reop["status"], "rework")

            # Restart persistence check
            db_path = svc.config.db_path
            svc.close()
            store2 = StudioStore(db_path)
            svc2 = StudioService(store2, load_config(db_path=db_path))
            resources.callback(svc2.close)
            reloaded = svc2.get_scene(token)
            self.assertEqual(reloaded["scene"]["status"], "rework")
            self.assertEqual(reloaded["scene"]["rework_count"], 2)
            self.assertEqual(len(store2.list_exports(token)), 1)

    def test_track_batch_ops_undo_and_timing_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            svc, token = self._setup_service(tmp)
            resources.callback(svc.close)

            sc = svc.store.get_scene(token)
            assert sc is not None
            r = sc.revision

            # Create F0 and F4 for car-a -> interpolates F1..F3
            r = svc.upsert_box(
                token,
                {
                    "base_revision": r,
                    "frame_index": 0,
                    "track_id": "car-a",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [10.0, 0.0, 0.85],
                    "size_wlh": [1.8, 4.4, 1.6],
                    "yaw_deg": 0.0,
                    "actor": "an",
                    "role": "labeler",
                },
            )["revision"]
            r = svc.upsert_box(
                token,
                {
                    "base_revision": r,
                    "frame_index": 4,
                    "track_id": "car-a",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [20.0, 0.0, 0.85],
                    "size_wlh": [2.0, 4.8, 1.8],
                    "yaw_deg": 0.0,
                    "actor": "an",
                    "role": "labeler",
                },
            )["revision"]

            # Sync size to F4
            r = svc.apply_track_op(
                token,
                {"op": "sync_size", "track_id": "car-a", "frame_index": 4, "base_revision": r, "actor": "an", "role": "labeler"},
            )["revision"]
            f0_box = svc.store.get_box(token, 0, "car-a")
            assert f0_box is not None
            self.assertEqual(f0_box.size_wlh, (2.0, 4.8, 1.8))

            # Undo restores F0 size back to (1.8, 4.4, 1.6)
            r = svc.undo(token, {"base_revision": r, "actor": "an", "role": "labeler"})["revision"]
            f0_restored = svc.store.get_box(token, 0, "car-a")
            assert f0_restored is not None
            self.assertEqual(f0_restored.size_wlh, (1.8, 4.4, 1.6))

            # Set class across track
            r = svc.apply_track_op(
                token,
                {"op": "set_class", "track_id": "car-a", "class_name": "truck", "base_revision": r, "actor": "an", "role": "labeler"},
            )["revision"]
            self.assertEqual(svc.store.get_box(token, 2, "car-a").class_name, "truck")

            # Split at F2 into car-b, then merge back, then test 409 collision on merge
            r = svc.apply_track_op(
                token,
                {"op": "split", "track_id": "car-a", "frame_index": 2, "new_track_id": "car-b", "base_revision": r, "actor": "an", "role": "labeler"},
            )["revision"]
            self.assertEqual([b.frame_index for b in svc.store.list_track_boxes(token, "car-a")], [0, 1])
            self.assertEqual([b.frame_index for b in svc.store.list_track_boxes(token, "car-b")], [2, 3, 4])

            r = svc.apply_track_op(
                token,
                {"op": "merge", "track_id": "car-a", "target_track_id": "car-b", "base_revision": r, "actor": "an", "role": "labeler"},
            )["revision"]
            self.assertEqual(len(svc.store.list_track_boxes(token, "car-b")), 0)
            self.assertEqual(len(svc.store.list_track_boxes(token, "car-a")), 5)

            # Truncate after F2
            r = svc.apply_track_op(
                token,
                {"op": "truncate", "track_id": "car-a", "frame_index": 2, "direction": "after", "base_revision": r, "actor": "an", "role": "labeler"},
            )["revision"]
            self.assertEqual([b.frame_index for b in svc.store.list_track_boxes(token, "car-a")], [0, 1, 2])

            # Delete track
            r = svc.apply_track_op(
                token,
                {"op": "delete_track", "track_id": "car-a", "base_revision": r, "actor": "an", "role": "labeler"},
            )["revision"]
            self.assertEqual(len(svc.store.list_track_boxes(token, "car-a")), 0)

            # Stale revision returns 409
            with self.assertRaises(ConflictError) as stale:
                svc.apply_track_op(
                    token,
                    {"op": "accept_prelabels", "scope": "scene", "base_revision": r - 1, "actor": "an", "role": "labeler"},
                )
            self.assertEqual(stale.exception.code, "revision_conflict")


if __name__ == "__main__":
    unittest.main()
