"""Live HTTP API and static web asset integration tests on ephemeral loopback port."""

from __future__ import annotations

import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from n1_02b.config import load_config
from n1_02b.server import create_server


class TestHttpApi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        cfg = load_config(
            host="127.0.0.1",
            port=0,
            db_path=root / "studio.sqlite3",
            sample_dir=root / "sample",
        )
        web = root / "dist"
        (web / "assets").mkdir(parents=True)
        for name in ("index.html", "studio.html", "assets/app.js", "assets/app.css", "assets/font.woff2"):
            (web / name).write_bytes(b"static fixture for " + name.encode())
        self.server = create_server(cfg, web_dir=web, quiet=True)
        self.port = self.server.server_address[1]
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=3)
        self._tmp.cleanup()

    def _req(
        self,
        method: str,
        path: str,
        body: dict | str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            req_headers = {"X-Actor": "api-user", "X-Role": "reviewer"}
            if headers:
                req_headers.update(headers)
            raw_body: bytes | None = None
            if isinstance(body, dict):
                raw_body = json.dumps(body).encode("utf-8")
                req_headers.setdefault("Content-Type", "application/json")
            elif isinstance(body, str):
                raw_body = body.encode("utf-8")
                req_headers.setdefault("Content-Type", "application/json")
            conn.request(method, path, body=raw_body, headers=req_headers)
            resp = conn.getresponse()
            data = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, data
        finally:
            conn.close()

    def _json(self, method: str, path: str, body: dict | str | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict]:
        status, _, raw = self._req(method, path, body=body, headers=headers)
        return status, json.loads(raw.decode("utf-8"))

    def test_api_only_serves_health_without_exposing_frontend(self) -> None:
        cfg = load_config(host="127.0.0.1", port=0, db_path=Path(self._tmp.name) / "api.sqlite3")
        with create_server(cfg, api_only=True, quiet=True) as api:
            thread = threading.Thread(target=api.serve_forever, daemon=True)
            thread.start()
            try:
                self.port = api.server_address[1]
                self.assertEqual(self._json("GET", "/api/health")[0], 200)
                for path in ("/", "/studio.html", "/assets/app.js", "/assets/app.css"):
                    self.assertEqual(self._req("GET", path)[0], 404, path)
            finally:
                api.shutdown()
                thread.join(timeout=3)

    def test_static_assets_and_path_traversal_guard(self) -> None:
        for path, expected_ct in (
            ("/", "text/html"),
            ("/studio.html", "text/html"),
            ("/assets/app.js", "application/javascript"),
            ("/assets/app.css", "text/css"),
            ("/assets/font.woff2", "font/woff2"),
        ):
            status, hdrs, body = self._req("GET", path)
            self.assertEqual(status, 200, f"Failed static GET {path}")
            self.assertIn(expected_ct, hdrs.get("content-type", ""))
            self.assertGreater(len(body), 10)

        for bad_path in ("/../pyproject.toml", "/%2e%2e/pyproject.toml", "/..\\pyproject.toml"):
            status, _hdrs, _body = self._req("GET", bad_path)
            self.assertIn(status, (400, 403, 404))

    def test_full_api_pipeline_and_error_contracts(self) -> None:
        st, health = self._json("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(health["status"], "ok")

        st, tax = self._json("GET", "/api/taxonomy")
        self.assertEqual(st, 200)
        self.assertEqual(len(tax["classes"]), 8)

        # Ingest sample batch
        st, ing = self._json("POST", "/api/ingest/sample", {})
        self.assertEqual(st, 200)
        self.assertEqual(len(ing["ingest"]["ingested"]), 3)

        st, scenes_res = self._json("GET", "/api/scenes")
        self.assertEqual(st, 200)
        self.assertEqual(len(scenes_res["scenes"]), 3)
        sc0 = next(s for s in scenes_res["scenes"] if s["name"] == "sample-urban-intersection")
        token = sc0["scene_token"]

        # Fetch frame + points3d
        st, frame_res = self._json("GET", f"/api/scenes/{token}/frames/0?stride=2")
        self.assertEqual(st, 200)
        self.assertGreater(len(frame_res["points_xyz"]), 100)
        self.assertGreater(len(frame_res["boxes"]), 4)

        st, pts_res = self._json("GET", f"/api/scenes/{token}/frames/0/points3d?stride=2")
        self.assertEqual(st, 200)
        self.assertEqual(len(pts_res["points_xyz"]), pts_res["point_count"] * 3)

        # Reject NaN JSON -> 400
        st, err_nan = self._json(
            "POST",
            f"/api/scenes/{token}/boxes",
            '{"base_revision": 1, "frame_index": 0, "center_xyz": [NaN, 0, 0], "yaw_deg": 0}',
        )
        self.assertEqual(st, 400)
        self.assertEqual(err_nan["error"], "malformed_json")

        # Stale revision -> 409
        st, err_stale = self._json(
            "POST",
            f"/api/scenes/{token}/boxes",
            {"base_revision": 999, "frame_index": 0, "center_xyz": [5.0, 0.0, 0.0], "yaw_deg": 0.0},
        )
        self.assertEqual(st, 409)
        self.assertEqual(err_stale["error"], "revision_conflict")

        # Upsert box in lidar coords + undo + delete
        st, sc_detail = self._json("GET", f"/api/scenes/{token}")
        rev = sc_detail["scene"]["revision"]

        st, up = self._json(
            "POST",
            f"/api/scenes/{token}/boxes",
            {
                "base_revision": rev,
                "frame_index": 0,
                "class_name": "car",
                "frame": "lidar",
                "center_xyz": [10.0, 1.0, -1.0],
                "yaw_deg": 15.0,
            },
        )
        self.assertEqual(st, 200)
        rev = up["revision"]
        new_tid = up["box"]["track_id"]

        st, undo_res = self._json("POST", f"/api/scenes/{token}/undo", {"base_revision": rev})
        self.assertEqual(st, 200)
        rev = undo_res["revision"]

        # QC check
        st, qc = self._json("GET", f"/api/scenes/{token}/qc")
        self.assertEqual(st, 200)
        self.assertGreater(qc["summary"]["total"], 0)

        # Create & resolve issue, submit, approve, release
        st, iss = self._json(
            "POST",
            f"/api/scenes/{token}/issues",
            {
                "base_revision": rev,
                "frame_index": 0,
                "track_id": new_tid,
                "issue_type": "other",
                "severity": "minor",
                "comment": "Check alignment",
            },
        )
        self.assertEqual(st, 200)
        rev = iss["revision"]

        st, iss_u = self._json(
            "PATCH",
            f"/api/scenes/{token}/issues/{iss['issue']['issue_id']}",
            {"base_revision": rev, "status": "resolved"},
        )
        self.assertEqual(st, 200)
        rev = iss_u["revision"]

        st, sub = self._json(
            "POST",
            f"/api/scenes/{token}/workflow",
            {"action": "submit_qa", "base_revision": rev},
        )
        self.assertEqual(st, 200)
        rev = sub["revision"]

        st, app = self._json(
            "POST",
            f"/api/scenes/{token}/workflow",
            {"action": "approve", "base_revision": rev},
        )
        self.assertEqual(st, 200)
        rev = app["revision"]

        st, rel = self._json(
            "POST",
            f"/api/scenes/{token}/release",
            {"format": "standard", "base_revision": rev},
        )
        self.assertEqual(st, 200)
        self.assertEqual(rel["status"], "exported")

        st, exp_get = self._json("GET", f"/api/scenes/{token}/export?format=nuscenes")
        self.assertEqual(st, 200)
        self.assertEqual(exp_get["payload"]["schema_version"], "nuscenes-compat-1.0")


if __name__ == "__main__":
    unittest.main()
