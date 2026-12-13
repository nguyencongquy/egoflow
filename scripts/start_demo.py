"""Prepare and serve the QC and Legacy demos without replacing saved labels."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DB = Path("demo_database/verified.sqlite3")
HOST = "127.0.0.1"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def check_demo(demo: Path, data: Path):
    """Refuse to mix a previous single-suite database with the new catalog."""
    catalog = demo / "scenarios/catalog.json"
    db = demo / DB
    error = f"Missing or outdated demo data at {demo}. Use --demo with a fresh directory."
    if not catalog.is_file() or not db.is_file():
        raise SystemExit(error)
    try:
        entries = json.loads(catalog.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise SystemExit(error) from None
    cases = entries.get("cases", [])
    expected = {f"{prefix}{n:02}" for prefix in ("", "legacy-") for n in range(1, 9)}
    if len(cases) != len(expected) or {c["id"] for c in cases} != expected or len(entries.get("clean", [])) != 2:
        raise SystemExit(error)
    if any(not (demo / "scenarios" / group / f"{cid}.json").is_file()
           for cid in expected for group in ("anchors", "references")):
        raise SystemExit(error)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        roots = dict(conn.execute("SELECT scene_token, dataroot FROM scenes"))
    for scene in [*cases, *entries["clean"]]:
        path = roots.get(scene["scene_token"])
        if not path or Path(path) not in (data, demo / "sensors") or not (Path(path) / "samples").is_dir():
            raise SystemExit(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=58962)
    parser.add_argument("--demo", type=Path, default=ROOT / "artifacts/demo-combined")
    parser.add_argument("--data", type=Path, default=ROOT / "data/nuscenes-mini")
    parser.add_argument("--sample", action="store_true", help="Use the three built-in scenes instead")
    parser.add_argument("--prepare-only", action="store_true", help="Build the research demo without serving")
    args = parser.parse_args()
    demo, data = args.demo.resolve(), args.data.resolve()
    if args.sample and args.prepare_only:
        parser.error("--prepare-only requires the research dataset.")
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    if not args.prepare_only:
        with socket.socket() as sock:
            try:
                sock.bind((HOST, args.port))
            except OSError:
                parser.error(f"Port {args.port} is busy. Use --port to select another.")
    if not args.sample:
        if demo.exists():
            check_demo(demo, data)
        elif not (data / "v1.0-mini/sample_annotation.json").is_file():
            parser.error(f"nuScenes mini is missing at {data}. Set --data or use --sample for three synthetic scenes.")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm or not shutil.which("uv") or not shutil.which("node"):
        parser.error("Install uv, Node.js 22.13+ and npm.")
    os.environ["PYTHONUTF8"] = "1"
    os.environ["UV_PROJECT_ENVIRONMENT"] = str(ROOT / "backend/.venv")
    extras = [] if args.sample else ["--extra", "lidar"]
    run("uv", "sync", "--project", "backend", "--frozen", "--inexact", *extras)
    python = ROOT / "backend/.venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    # npm ci removes existing modules, including native binaries locked by a running Vite.
    run(npm, "--prefix", "frontend", "install", "--no-save", "--no-audit", "--no-fund")
    web = ROOT / "artifacts/studio-web"
    run(npm, "--prefix", "frontend", "run", "build", "--", "--outDir", web)
    if args.sample:
        os.environ.pop("N1_RESEARCH_DATA", None)
        db = ROOT / "artifacts/demo-sample.sqlite3"
    else:
        os.environ.setdefault("N1_LIDAR_ASSIST", "demo")
        if not demo.exists():
            demo.parent.mkdir(parents=True, exist_ok=True)
            # Publish only after a successful build. Sensors stay at their original paths.
            with TemporaryDirectory(dir=demo.parent) as temp:
                staging = Path(temp) / "demo"
                run(python, "-B", "-m", "scripts.prepare_research_demo", "--data", data,
                    "--demo", staging, "--use-source-sensors")
                check_demo(staging, data)
                staging.rename(demo)
        db = demo / DB
        os.environ["N1_RESEARCH_DATA"] = str(demo / "scenarios")
        print(f"8 QC + 8 Legacy + 2 blank scenes · {db}", flush=True)
    if not args.prepare_only:
        print(f"http://{HOST}:{args.port}/studio.html#/", flush=True)
        run(python, "-u", "-B", "-m", "n1_02b", "serve", "--host", HOST, "--port", str(args.port),
            "--db", db, "--web-dir", web, *(["--sample"] if args.sample else []))


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except KeyboardInterrupt:
        pass
