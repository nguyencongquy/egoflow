"""Validate the public benchmark snapshot and the packaged Studio without nuScenes."""
import csv
from pathlib import Path
from collections import defaultdict, Counter
import tempfile
import subprocess
import sys
import urllib.request
import re

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "research" / "Audit_before_V12"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def audit():
    with (AUDIT / "stages.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    tracks = defaultdict(list)
    for row in rows:
        tracks[row["case"]].append(row)
        require(row["v7"] == row["replay7"], "V7 replay differs")
    require(len(tracks) == 71, "Expected 71 intervals")
    groups = Counter()
    for track in tracks.values():
        require(sorted(int(r["step"]) for r in track) == list(range(1, 16)), "Missing step")
        for key in ("valid", "emit", "geo", "passed"):
            if not all(float(r[key] or 0) for r in track):
                groups[key] += 1
                break
        else:
            groups["complete"] += 1
    require(groups == dict(valid=16, emit=16, geo=35, passed=3, complete=1), str(groups))
    for key, expected in zip(("v7", "V8_quality", "V9_cluster", "V10", "V11"), (357, 369, 398, 417, 426)):
        require(sum(int(row[key]) for row in rows) == expected, key)
    print("Audit snapshot OK · 1,065 rows · 71 intervals · 426 accepted")


def smoke():
    require((ROOT / "frontend/dist/studio.html").is_file(), "Build the frontend first: npm --prefix frontend run build")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        args = [sys.executable, "-B", "-m", "n1_02b", "serve", "--sample", "--host", "127.0.0.1", "--port", "0", "--db", str(base/"test.sqlite3")]
        import os
        env = {**os.environ, "N1_SAMPLE_DIR": str(base/"sample")}
        env.pop("N1_RESEARCH_DATA", None)
        env["PYTHONPATH"] = str(ROOT / "backend")
        with subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, text=True, env=env) as server:
            try:
                for line in server.stdout:
                    match = re.search(r"http://127[.]0[.]0[.]1:[0-9]+", line)
                    if match:
                        break
                else:
                    raise RuntimeError("Studio failed to start")
                def get(path):
                    with urllib.request.urlopen(match.group() + path, timeout=10) as response:
                        content = response.read()
                        require(response.status == 200 and content, path)
                        return content

                get("/api/health")
                for page in ("/", "/studio.html", "/dashboard.html"):
                    html = get(page).decode("utf-8")
                    assets = re.findall(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"', html)
                    for suffix in (".js", ".css"):
                        require(any(path.endswith(suffix) for path in assets), f"{page} lacks Vite {suffix}")
                    for path in assets:
                        get(path)
                print("Studio OK · sample, API, home, Studio and dashboard bundles")
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    audit()
    smoke()
