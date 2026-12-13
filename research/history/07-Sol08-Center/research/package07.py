"""Create the local review bundle and record exact source/evidence hashes."""
import hashlib, json, os, platform, sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from io_data import ROOT, DATA
from sensors07 import FAST
from archive07 import S06

def hash_file(path):
    with path.open("rb") as fd:
        return hashlib.file_digest(fd,"sha256").hexdigest()

def meta(path):
    return dict(bytes=path.stat().st_size,sha256=hash_file(path))

def main():
    os.chdir(ROOT)
    for path in ("results/verification.json","results/point-count-verification.json","results/fresh-baselines.json"):
        assert Path(path).is_file(),path
    assert Path("logs/live-before.sha").read_bytes()==Path("logs/live-after.sha").read_bytes()
    assert Path("logs/process-before.txt").read_bytes()==Path("logs/process-after.txt").read_bytes()
    main_docs=[*ROOT.glob("*.md"),*ROOT.glob("*.html"),ROOT/"RESEARCH_ONLY.patch",ROOT/"requirements-research.txt"]
    dirs=("research","candidate","results","inputs","logs","scratch/repeat")
    docs=main_docs+[p for d in dirs for p in (ROOT/d).rglob("*") if p.is_file() and not p.name.startswith(".") and p.suffix!=".pyc"]
    assets=sorted((ROOT/"local-only").glob("*.jpg"))
    source=sorted((ROOT/"reference/A/n1_02b").glob("*.py"))
    references=[ROOT/"reference/lidar_tracking.py",*source]
    pinned=[
        S06/"results/full/requests.json",S06/"results/full/predictions.jsonl.gz",
        S06/"results/full/frame-scores.jsonl.gz",S06/"results/full/segments.json",
        S06/"candidate/motion06.py",S06/"reference/lidar_tracking.py",
    ]
    pinned += [root/"v1.0-mini"/name for root in (DATA,FAST)
               for name in ("sample.json","sample_data.json","calibrated_sensor.json","ego_pose.json")]
    pinned += [DATA/"v1.0-mini"/"sample_annotation.json"]
    env=dict(python=sys.version.split()[0],platform=platform.platform(),hardware="Apple M4 Pro",
             seed=20261213,workers=1,math_threads=1,ram_limit_gb=4,artifact_limit_gb=2)
    files={str(p.relative_to(ROOT)):meta(p) for p in sorted(docs+assets+references)}
    external={str(p.relative_to(ROOT.parent.parent)):meta(p) for p in pinned if p.exists()}
    manifest=dict(environment=env,live_integrity=dict(pid=90925,matched_source_files=23128,listener_matches=True),
        files=files,frozen_external_inputs=external,
        local_only=["db/snapshot.sqlite3","reference/A (Studio source copy)","local-only (sensor images)"],
        scan_manifest=json.loads(Path("results/archive.json").read_text())["sweep_inventory"])
    Path("manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n")
    archive=Path("SOL07_REVIEW.zip")
    with ZipFile(archive,"w",ZIP_DEFLATED,compresslevel=6) as zip:
        for p in sorted(docs+[ROOT/"manifest.json",ROOT/"reference/lidar_tracking.py"]):
            zip.write(p,p.relative_to(ROOT))
    with ZipFile(archive) as zip:
        assert zip.testzip() is None
        assert not any(n.endswith((".sqlite3",".jpg",".bin",".pyc")) for n in zip.namelist())
        print(f"{len(zip.namelist())} members, {archive.stat().st_size} bytes")
    Path("SOL07_REVIEW.zip.sha256").write_text(f"{hash_file(archive)}  {archive.name}\n")

if __name__=="__main__":
    main()
