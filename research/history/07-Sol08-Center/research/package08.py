"""Record integrity and create a sensor-free public-reference review ZIP."""
from collections import defaultdict
import gzip,hashlib,io,json,platform,sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from archive06 import records
from common08 import S07
from io_data import ROOT,load,dump
from sensors07 import FAST

def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src,"sha256").hexdigest()

def filerecord(path):
    return dict(bytes=path.stat().st_size,sha256=sha(path))

def subset_bytes(path,keys):
    buffer=io.BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode="wb",compresslevel=4,mtime=0) as fd:
        for r in records(path):
            if r["id"] in keys:
                fd.write((json.dumps(r,allow_nan=False,separators=(",",":"))+"\n").encode())
    return buffer.getvalue()

def split(out):
    by=defaultdict(dict)
    for mode in ("pairs","roll","intervals"):
        for row in load(out/f"{mode}-requests.json"):
            x=by[row["log"]].setdefault(mode,dict(scenes=set(),requests=0))
            x["scenes"].add(row["scene"])
            x["requests"]+=1
    dev=sorted(by)[:2]
    for log,val in sorted(by.items()):
        for part in val.values():
            part["scenes"]=sorted(part["scenes"])
        val["role"]="development" if log in dev else "locked_retrospective"
        val["exclude0103_sensitivity"]=(log=="53cf9c55dd8644bea67b9f009fc1ee38")
    dump(out/"split-manifest.json",dict(seed=20261213,log_groups=by,unseen="PENDING"))

def main():
    out=ROOT/"results"
    split(out)
    logs=ROOT/"logs"
    assert (logs/"live-before.sha").read_bytes()==(logs/"live-after.sha").read_bytes()
    assert (logs/"process-before.txt").read_bytes()==(logs/"process-after.txt").read_bytes()
    old=(S07/"results")
    files=sorted([*ROOT.glob("*.md"),*ROOT.glob("*.html"),ROOT/"requirements-research.txt",
                  *out.glob("*"),*(ROOT/"research").glob("*08.*"),*(ROOT/"candidate").glob("*08.py"),
                  *(ROOT/"reference"/"A"/"n1_02b").glob("*.py"),*(ROOT/"local-only").glob("*.jpg")])
    external=[old/f for f in ("first-stage-ledger.json","pairs-requests.json","pairs-scores.jsonl.gz",
        "roll-scores.jsonl.gz","intervals-scores.jsonl.gz","intervals-predictions.jsonl.gz","intervals-requests.json",
        "roll-requests.json")]
    external.extend(FAST/"v1.0-mini"/p for p in ("sample_data.json","ego_pose.json","calibrated_sensor.json"))
    manifest=dict(environment=dict(seed=20261213,python=sys.version.split()[0],platform=platform.platform(),
        hardware="Apple M4 Pro",one_worker_per_run=True,threads=1,
        peak_observed_rss_bytes=923058176,compute_budget_minutes=90),
        live=dict(pid=90925,matched_files=23128,matched_listener=True),
        outputs={str(p.relative_to(ROOT)):filerecord(p) for p in files if p.is_file()},
        frozen_external_inputs={str(p.relative_to(ROOT.parent)):filerecord(p) for p in external},
        inherited_scan_inventory=load(old/"archive.json")["sweep_inventory"],
        bundle="Public reference-seeded metrics and records. Named/manual request rows and sensors remain local.")
    dump(ROOT/"manifest.json",manifest)
    stage=ROOT/"SOL08_REVIEW.zip"
    case_ids={r["id"] for r in load(out/"intervals-requests.json") if r["panel"]=="I-history"}
    with ZipFile(stage,"w",ZIP_DEFLATED,compresslevel=6) as z:
        note=("# Review bundle\n\nOffline public-reference demo and paired records. Raw sensors, photos, "
              "named/manual interval records and database files stay in the original workspace. "
              "The benchmark summaries include aggregate results from the full local study. "
              "See START_HERE.md for full replay inputs.\n")
        z.writestr("REVIEW_CONTENTS.md",note)
        for p in [*ROOT.glob("*.md"),ROOT/"requirements-research.txt",ROOT/"manifest.json",ROOT/"inputs/two-anchors-example.json"]:
            z.write(p,p.relative_to(ROOT))
        z.write(ROOT/"scratch"/"demo-public.html","DEMO_VI.html")
        z.writestr("CONTACT_SHEETS_VI.html","<!doctype html><meta charset='utf-8'><p>Ảnh camera chỉ có trong thư mục nghiên cứu cục bộ.</p>")
        for p in sorted([p for p in (ROOT/"candidate").glob("*.py")]+[p for p in (ROOT/"research").glob("*") if p.suffix in (".py",".sh",".html") and "07.sh" not in p.name]):
            z.write(p,p.relative_to(ROOT))
        for file in sorted(out.glob("*")):
            name=file.name
            if name.startswith("b1-candidates") or name.startswith("fixed-corrected"): continue
            if name=="intervals-requests.json":
                z.writestr("results/"+name,json.dumps([q for q in load(file) if q["id"] in case_ids],ensure_ascii=False))
            elif name.startswith("intervals-") and name.endswith(".gz"):
                z.writestr("results/"+name,subset_bytes(file,case_ids))
            elif file.is_file():
                z.write(file,file.relative_to(ROOT))
        for file in ("process-before.txt","process-after.txt","live-before.sha","live-after.sha","input-check.txt",
                     "entry-smoke.log","tests.log","viewer-test.log","prediction-seals.sha","final-lock.sha"):
            z.write(logs/file,"logs/"+file)
    with ZipFile(stage) as z:
        assert z.testzip() is None
        assert not any(n.endswith((".jpg",".png",".pcd",".sqlite3",".bin",".pyc")) for n in z.namelist())
        assert "results/b1-candidates.jsonl.gz" not in z.namelist()
        print(len(z.namelist()),stage.stat().st_size)
    (ROOT/"SOL08_REVIEW.zip.sha256").write_text(f"{sha(stage)}  {stage.name}\n")

if __name__=="__main__":
    main()
