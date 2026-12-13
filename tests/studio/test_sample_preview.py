"""Simulated actors provide a reference only in this test."""

from math import degrees, dist
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from n1_02b.config import load_config
from n1_02b.sample_data import _scene_actors
from n1_02b.service import StudioService
from n1_02b.store import StudioStore


class TestSamplePreview(unittest.TestCase):
    def test_scan_follow_exit_and_two_manual_anchors(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = load_config(db_path=root / "test.sqlite", sample_dir=root / "sample")
            service = StudioService(StudioStore(cfg.db_path), cfg)
            self.addCleanup(service.close)
            service.ingest_sample()
            token = "sample-scene-0002"

            def mark(actor, index):
                service.upsert_box(
                    token,
                    dict(
                        base_revision=service.store.get_scene(token).revision,
                        frame_index=index,
                        track_id=actor.track_id,
                        class_name=actor.class_name,
                        frame="global",
                        center_xyz=actor.center_xyz,
                        size_wlh=actor.size_wlh,
                        yaw_deg=degrees(actor.yaw_rad),
                    ),
                )

            for actor in _scene_actors(1, 0):
                mark(actor, 0)
            revision = service.store.get_scene(token).revision
            for f in range(1, 16):
                response = service.get_frame(token, f)
                previews = {p["track_id"]: p for p in response["previews"]}
                actors = _scene_actors(1, f)
                self.assertEqual(set(previews), {a.track_id for a in actors})
                for actor in actors:
                    box = previews[actor.track_id]
                    self.assertEqual(box["method_used"], "sample_scan_match")
                    self.assertLess(dist(box["center_xyz"], actor.center_xyz), 0.01)
            self.assertEqual(service.store.get_scene(token).revision, revision)
            self.assertEqual(len(service.store.list_boxes(token)), 4)
            mark(_scene_actors(1, 15)[0], 15)
            for f in range(1, 15):
                box = service.get_frame(token, f)["boxes"][0]
                self.assertEqual(box["source"], "interpolated")
                self.assertEqual(box["method_used"], "linear")
                self.assertLess(
                    dist(box["center_xyz"], _scene_actors(1, f)[0].center_xyz), 0.01
                )
            self.doCleanups()
