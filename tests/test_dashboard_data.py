import unittest

from scripts.build_dashboard_data import build


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build()

    def test_tracks_and_coverage(self):
        overview = self.data["overview"]
        self.assertEqual(overview["indexed_tracks"], 183)
        self.assertEqual(overview["scored_tracks"], 182)
        self.assertEqual(overview["unscored_ids"], ["Z38"])
        self.assertEqual(
            overview["demo_interpolation"],
            dict(total=53, valid=51, v6=51, v7_trial=51, rescued=0, broken=0),
        )

    def test_demo_windows(self):
        cases = {c["id"]: c for c in self.data["demo-cases"]}
        self.assertEqual(len(cases), 8)
        self.assertEqual(cases["02"]["cat"], "vehicle.bus.rigid")
        self.assertNotEqual(cases["03"]["track"], cases["08"]["track"])
        rows = self.data["per-frame-results"]
        missing = [
            (r["case"], r["frame"]) for r in rows if r["v7_trial"]["pass"] is None
        ]
        self.assertEqual(missing, [("04", 23), ("04", 24)])
        windows = [
            (w["left"], w["right"]) for w in cases["05"]["windows"] if w["task"] == "I"
        ]
        self.assertEqual(windows, [(0, 2), (8, 13)])
        forecast = [r for r in rows if r["case"] == "07" and r["task"] == "P"]
        self.assertEqual([r["frame"] for r in forecast], [21, 22, 23, 24])
        self.assertFalse(any(r["v6"]["pass"] for r in forecast))

    def test_paired_results(self):
        for row in self.data["algorithm-comparison"].values():
            self.assertEqual(
                row["v7_trial"] - row["v6"], row["rescued"] - row["broken"]
            )
        ground = self.data["ground-segmentation"]["L"]
        self.assertEqual(
            (
                ground["road_available"],
                ground["v6"]["road"],
                ground["v7_trial"]["road"],
            ),
            (934, 160, 114),
        )
        limits = self.data["research-limitations"]
        for task, n, passed in [("I", 163, 15), ("L", 71, 1), ("P", 173, 3)]:
            result = limits["whole_windows"][task]
            self.assertEqual(
                (result["n"], result["v6"], result["v7_trial"]), (n, passed, passed)
            )
        self.assertEqual(limits["reference_assisted_qc"]["V11"], 426)
        self.assertIsNone(limits["cvat_time_saved"])
