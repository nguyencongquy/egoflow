"""Guard the optional boundary and replay invariants without downloading nuScenes."""

import ast
import csv
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

from n1_02b import lidar_assist

ROOT = Path(__file__).resolve().parents[2]


class IntegrationTests(TestCase):
    def test_opt_in_and_sample(self):
        scene = SimpleNamespace(
            scene_token="sample-scene-0002", dataroot=".", batch_id="research-guide"
        )
        with patch.dict(os.environ, N1_LIDAR_ASSIST="1"):
            self.assertFalse(lidar_assist.enabled(scene))
        scene.scene_token = "real"
        with patch.dict(os.environ, N1_LIDAR_ASSIST="0"):
            self.assertFalse(lidar_assist.enabled(scene))
        scene.batch_id = "ordinary"
        with patch.dict(os.environ, N1_LIDAR_ASSIST="demo"):
            self.assertFalse(lidar_assist.enabled(scene))

    def test_no_offline_imports(self):
        for p in (ROOT / "backend/egoflow_lidar").glob("*.py"):
            for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn(
                        node.module,
                        {
                            "n1_02b.store",
                            "n1_02b.independent_scorer",
                            "n1_02b.research_compare",
                        },
                    )
                if isinstance(node, ast.Import):
                    self.assertFalse(
                        any(
                            x.name.startswith(("research", "n1_02b."))
                            for x in node.names
                        )
                    )

    def test_paired_evidence(self):
        roster = json.loads((ROOT / "research/yaw_qc/roster.json").read_text(encoding="utf-8"))
        with (ROOT / "docs/STUDIO_QC.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        for task, count in (("interval", 51), ("forecast", 9), ("preview", 9)):
            subset = [r for r in rows if r["task"] == task]
            self.assertEqual({r["case"] for r in subset}, {c["id"] for c in roster})
            self.assertEqual(len({(r["case"], r["frame"]) for r in subset}), count)
            for row in subset:
                for arm in ("before", "after"):
                    self.assertEqual(
                        int(row[arm + "_passed"]),
                        int(row[arm + "_strict"]) * int(row[arm + "_tight"]),
                    )


@skipUnless(lidar_assist.available(), "Requires the lidar extra")
class RuntimeTests(TestCase):
    def test_forecast_never_reads_target_scan(self):
        import numpy as np
        from egoflow_lidar import runtime

        frames = [SimpleNamespace(timestamp_us=i * 500000) for i in range(3)]
        box = dict(center_xyz=(0, 0, 0), size_wlh=(2, 4, 2), rotation_wxyz=(1, 0, 0, 0))
        anchors = [SimpleNamespace(frame_index=i, **box) for i in (0, 1)]
        with patch.object(
            runtime, "cloud", side_effect=[np.zeros((8, 3)), np.zeros((8, 3))]
        ) as scan:
            pair = runtime.Pair(None, frames, *anchors, "vehicle.car")
            self.assertEqual(pair.compute(2, "forecast"), runtime.geom(anchors[1]))
            self.assertEqual(scan.call_count, 2)

    def test_missing_and_empty_scan_decline_fit(self):
        import numpy as np
        from egoflow_lidar import runtime

        shape = ((0, 0, 0), (2, 4, 2), (1, 0, 0, 0))
        with patch.object(
            runtime, "cloud", side_effect=[FileNotFoundError(), np.empty((0, 3))]
        ):
            for _ in range(2):
                self.assertFalse(
                    runtime.fit(None, None, shape, "vehicle.car")["accepted"]
                )

    def test_review_respects_absence(self):
        from egoflow_lidar.runtime import review_hint

        self.assertIsNone(
            review_hint(
                None,
                [],
                [],
                [SimpleNamespace(start_frame=4, end_frame=5)],
                SimpleNamespace(frame_index=2),
                SimpleNamespace(frame_index=8),
            )
        )
