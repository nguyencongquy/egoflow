"""Recreate the 16 V8 quality estimators from archived features in a new directory."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def rebuild(out):
    root = Path(__file__).resolve().parents[1] / "research"
    out.mkdir(parents=True, exist_ok=False)
    dest = out / "V8_quality"
    dest.mkdir()
    (out / "V8_motion").mkdir()
    shutil.copyfile(root / "V8_motion/audit.csv", out / "V8_motion/audit.csv")
    for name in ("0.csv", "X.csv", "Z.csv", "rank.py", "paired_model.py", "predict_quality.py"):
        shutil.copyfile(root / "V8_quality" / name, dest / name)
    for stage in ("rank.py", "paired_model.py"):
        subprocess.run([sys.executable, "-B", stage], cwd=dest, check=True)
    models = list((dest / "models").glob("*.joblib"))
    if len(models) != 16:
        raise RuntimeError(f"Expected 16 estimators, got {len(models)}")
    print(dest / "models")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory")
    rebuild(parser.parse_args().output.resolve())
