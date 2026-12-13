"""Regressions for the selected-track preview and bounded tail policies."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from n1_02b.config import load_config
from n1_02b.propagate import compute_bounded_extrapolation
from n1_02b.service import BadRequestError, StudioService
from n1_02b.store import StudioStore


class RecoveryWorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg = load_config(db_path=root / "studio.sqlite3", sample_dir=root / "sample")
        self.svc = StudioService(StudioStore(cfg.db_path), cfg)
        self.addCleanup(self.svc.close)
        self.svc.ingest_sample()
        self.store = self.svc.store
        self.token = "sample-scene-0001"
        self.track = "car-recovery"

    def payload(self):
        return {"base_revision": self.store.get_scene(self.token).revision}

    def save(self, index, **kwargs):
        return self.svc.upsert_box(self.token, {
            **self.payload(), "frame_index": index, "track_id": self.track,
            "class_name": "car", "frame": "global",
            "center_xyz": [10 + index, 0.0, 0.85], "size_wlh": [1.8, 4.4, 1.6], "yaw_deg": 0, **kwargs,
        })

    def op(self, op, **kwargs):
        return self.svc.apply_track_op(self.token, {
            **self.payload(), "op": op, "track_id": self.track, **kwargs,
        })

    def label(self, frame):
        return self.store.get_box(self.token, frame, self.track)

    def frame(self, index):
        return self.svc.get_frame(self.token, index, include_points=False)

    def test_demo_both_anchor_orders_delete_undo_and_reload(self):
        scenes = self.store.list_scenes_with_stats()
        self.assertEqual(len(scenes), 3)
        for scene in scenes:
            self.token = scene["scene_token"]
            for start, end in ((0, 4), (4, 0)):
                with self.subTest(scene=self.token, first=start):
                    self.track = f"demo-{start}"
                    original = self.store.list_boxes(self.token)
                    self.save(start)
                    self.save(end)

                    def sources():
                        return [(b.frame_index, b.source) for b in self.store.list_track_boxes(self.token, self.track)]

                    expected = [(0, "keyframe"), (1, "interpolated"), (2, "interpolated"),
                                (3, "interpolated"), (4, "keyframe")]
                    self.assertEqual(sources(), expected)
                    for idx in (1, 2, 3):
                        self.assertAlmostEqual(self.label(idx).center_xyz[0], 10 + idx)
                        self.assertEqual(tuple(self.label(idx).source_anchors), (0, 4))
                    self.svc.delete_box(self.token, 2, self.track, **self.payload())
                    self.assertEqual(sources(), expected[:2] + expected[3:])
                    self.svc.undo(self.token, self.payload())
                    self.assertEqual(sources(), expected)
                    self.svc.delete_box(self.token, end, self.track, **self.payload())
                    self.assertEqual(sources(), [(start, "keyframe")])
                    self.svc.undo(self.token, self.payload())
                    reopened = StudioStore(self.store.db_path)
                    try:
                        saved = reopened.list_track_boxes(self.token, self.track)
                        self.assertEqual([(b.frame_index, b.source) for b in saved], expected)
                        self.assertEqual([b for b in reopened.list_boxes(self.token) if b.track_id != self.track], original)
                    finally:
                        reopened.close()

    def test_real_data_hold_is_read_only_and_stops_after_second_anchor(self):
        self.save(0)
        revision = self.payload()
        f4 = self.frame(4)
        preview = next(b for b in f4["previews"] if b["track_id"] == self.track)
        self.assertEqual(preview["method_used"], "hold")
        self.assertEqual(preview["center_xyz"], [10.0, 0.0, 0.85])
        self.assertEqual(preview["source_anchors"], [0])
        self.assertIsNone(self.label(4))
        self.assertEqual(self.payload(), revision)

        self.save(4, auto_extrapolate=False)
        f5 = self.frame(5)
        self.assertNotIn(self.track, {b["track_id"] for b in f5["previews"]})
        self.assertIsNone(self.label(5))
        self.assertEqual(f5["tail_status"][self.track]["reason"], "disabled")
        self.svc.undo(self.token, self.payload())
        self.assertTrue(any(b["track_id"] == self.track for b in self.frame(5)["previews"]))

    def test_explicit_recompute_with_auto_off_and_tail_cleanup_protects_review(self):
        self.svc.update_scene_settings(self.token, {**self.payload(), "auto_interpolate": False})
        self.save(0)
        self.save(4, auto_extrapolate=True)
        self.assertIsNone(self.label(2))
        self.assertEqual(self.label(5).source, "propagated")
        self.op("interpolate")
        self.assertFalse(self.store.get_scene(self.token).auto_interpolate)
        self.assertEqual(self.label(2).source, "interpolated")

        self.op("accept_segment", start_frame=5, end_frame=5)
        reviewed = self.label(5)
        self.op("confirm_keyframe", frame_index=4, auto_extrapolate=False)
        self.assertEqual(self.label(5), reviewed)
        self.assertIsNone(self.label(6))
        self.assertFalse(self.label(4).attributes["auto_extrapolate"])
        self.op("interpolate")
        self.assertEqual(self.label(5), reviewed)
        self.assertIsNone(self.label(6))

    def test_inclusive_two_second_limit_with_irregular_frames(self):
        self.save(0)
        self.save(4, auto_extrapolate=True)
        track = self.store.list_track_boxes(self.token, self.track)
        end = self.label(4).timestamp_us
        elapsed = {5: 449_500, 6: 1_090_501, 7: 2_000_000, 8: 2_000_001}
        frames = [
            replace(frame, timestamp_us=end + elapsed[frame.frame_index])
            if frame.frame_index in elapsed else frame
            for frame in self.store.list_frames(self.token)
        ]
        predicted = compute_bounded_extrapolation(frames, track, ())
        self.assertEqual([box.frame_index for box in predicted], [5, 6, 7])
        self.assertEqual(predicted[-1].timestamp_us - end, 2_000_000)
        self.assertTrue(all(box.source_anchors == (0, 4) for box in predicted))
        self.assertEqual([box.frame_index for box in compute_bounded_extrapolation(frames[:7], track, ())], [5, 6])

    def test_end_track_keeps_reviewed_boxes_and_caps_future_recompute(self):
        self.save(0)
        self.save(4, auto_extrapolate=True)
        self.op("accept_segment", start_frame=6, end_frame=6)
        with self.assertRaisesRegex(BadRequestError, "overlaps a confirmed or reviewed box"):
            self.op("mark_absence", start_frame=6, end_frame=8, reason="exited_scene")
        self.assertEqual(self.label(6).review_state, "reviewed_accepted")
        self.op("mark_absence", start_frame=7, end_frame=8, reason="exited_scene")
        self.op("interpolate")
        self.assertIsNone(self.label(7))
        tail = self.frame(6)["tail_status"][self.track]
        self.assertEqual(tail["reviewed_frames"], [6])
        self.assertEqual(tail["reason"], "track_end")

    def test_preview_of_promoting_prediction_matches_commit_without_writing(self):
        self.save(0)
        self.save(4, auto_extrapolate=True)
        original = self.store.list_track_boxes(self.token, self.track)
        revision = self.payload()
        undos = self.store.count_undo(self.token)
        preview = self.op("confirm_keyframe", frame_index=2, auto_extrapolate=True, preview=True)
        self.assertEqual(self.store.list_track_boxes(self.token, self.track), original)
        self.assertEqual(self.payload(), revision)
        self.assertEqual(self.store.count_undo(self.token), undos)
        self.assertEqual(preview["updated_frames"][0]["frame_index"], 1)
        self.assertEqual(preview["removed_frames"], [7, 8])
        self.op("confirm_keyframe", frame_index=2, auto_extrapolate=True)
        self.assertEqual(self.label(2).attributes["provenance"]["anchor_origin"], "promote")
        for prediction in preview["updated_frames"]:
            saved = self.label(prediction["frame_index"])
            self.assertEqual((saved.center_xyz, saved.method_used), (prediction["after_center_xyz"], prediction["method_used"]))
        self.assertTrue(all(self.label(frame) is None for frame in preview["removed_frames"]))
