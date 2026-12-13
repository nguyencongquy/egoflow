"""Build a compact, sensor-free handoff under the audit directory."""
import hashlib,json,platform,sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[1]

def digest(path):
    with path.open("rb") as fd:
        return hashlib.file_digest(fd,"sha256").hexdigest()

def main():
    logs=ROOT/"logs"
    for pre,post in (("process-before.txt","process-after.txt"),("live-before.sha","live-after.sha")):
        assert (logs/pre).read_bytes()==(logs/post).read_bytes()
    assert json.loads((ROOT/"results/browser-results.json").read_text())["results"].get("exception") is None
    assert "PASS CAM-04" in (logs/"camera-edges.log").read_text()
    files=[*ROOT.glob("*.md"),ROOT/"SOL01_08_EVIDENCE.csv",
           *[p for folder in ("audit","pilot","test","reference") for p in (ROOT/folder).rglob("*") if p.is_file() and p.suffix not in (".pyc",)],
           *[p for p in (ROOT/"inputs").glob("*.txt") if p.name in ("proposal-p11.txt","proposal-p12.txt","proposal-p13.txt")],
           *[p for p in (ROOT/"results").glob("*.json") if p.name not in ("archived-selective-ledger.json","correction-replay.json")],
           *[logs/name for name in ("process-before.txt","process-after.txt","live-before.sha","live-after.sha","proposal.sha",
                  "cvat-local-build.txt","kit-replay.log","studio-unittest.log","camera-math.log","camera-edges.log")]]
    files=sorted(set(files))
    evidence=[ROOT/"results/correction-replay.json",ROOT/"results/archived-selective-ledger.json",
              *sorted((ROOT/"results").glob("*.png"))]
    meta={"environment":{"platform":platform.platform(),"packaging_python":sys.version.split()[0],"seed":20261213},
          "studio":{"pid":90925,"tree_hash_count":23128,"hashes_match":True},
          "measured_human_sessions":0,"cvat_parity":"PENDING",
          "files":{str(p.relative_to(ROOT)):{"sha256":digest(p),"bytes":p.stat().st_size} for p in files+evidence}}
    manifest=ROOT/"manifest.json"
    manifest.write_text(json.dumps(meta,indent=2)+"\n")
    bundle=ROOT/"EGOFLOW_EFFORT_REVIEW.zip"
    with ZipFile(bundle,"w",ZIP_DEFLATED,compresslevel=6) as z:
        for f in files+[manifest]:
            z.write(f,f.relative_to(ROOT))
    with ZipFile(bundle) as z:
        assert z.testzip() is None
        assert not any(f.endswith((".jpg",".png",".sqlite3",".pcd",".bin")) for f in z.namelist())
        assert "pilot/CVAT_SYNTHETIC.zip" in z.namelist()
        print(len(z.namelist()),bundle.stat().st_size)
    (ROOT/"EGOFLOW_EFFORT_REVIEW.zip.sha256").write_text(f"{digest(bundle)}  {bundle.name}\n")
if __name__=="__main__": main()
