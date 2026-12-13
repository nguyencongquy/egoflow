#!/usr/bin/env python3
"""Resumable Colab GPU all-10-class CenterPoint pre-labeling pipeline for nuScenes v1.0-mini.

Adapted from Khoa's verified CenterPoint pipeline (checkpoint 657f67e049c4...) with:
- Pinned Python 3.10 + CUDA 12.1 stack:
  torch==2.1.2, torchvision==0.16.2, mmcv==2.1.0, mmdet==3.2.0, mmdet3d==1.4.0,
  nuscenes-devkit==1.1.11, numpy==1.26.4.
- Explicit checkpoint SHA-256 verification (657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0).
- Per-scene resumable execution backed by scene_manifest_mini10.json and resume_manifest.json:
  any scene whose exported per_scene/<scene_name>_allclass_dets.json.gz already exists and matches
  its recorded SHA-256 is skipped automatically on resume.
- Preserves ALL 10 native CenterPoint detector classes (score >= 0.05):
  car, truck, bus, trailer, construction_vehicle, pedestrian, motorcycle, bicycle,
  traffic_cone, barrier. Never invents fine subtypes for coarse 'pedestrian' or 'bus'.
- Emits per-scene .json.gz files plus merged mini_allclass_dets.json.gz (and split files),
  verifies car-subset parity against Khoa's verified counts (3,370 mini_val / 6,298 mini_train),
  and measures pilot GPU runtime & peak VRAM for capacity planning.
- Downloads ONLY v1.0-mini.tgz by default (NO full trainval sensor download by default).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

PRIMARY_CONFIG_NAME = "centerpoint_voxel0075_second_secfpn_head-dcn-circlenms_8xb4-cyclic-20e_nus-3d"
PRIMARY_CONFIG_REL = f"configs/centerpoint/{PRIMARY_CONFIG_NAME}.py"
EXPECTED_CHECKPOINT_SHA256 = "657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0"
NUSCENES_MINI_URL = "https://www.nuscenes.org/data/v1.0-mini.tgz"
MMCV_FIND_LINKS = "https://download.openmmlab.com/mmcv/dist/cu121/torch2.1/index.html"
TORCH_INDEX_URL = "https://download.pytorch.org/whl/cu121"

SCORE_THRESHOLD = 0.05
NATIVE_CENTERPOINT_CLASSES: tuple[str, ...] = (
    "car",
    "truck",
    "bus",
    "trailer",
    "construction_vehicle",
    "pedestrian",
    "motorcycle",
    "bicycle",
    "traffic_cone",
    "barrier",
)
EXPECTED_CAR_PARITY: dict[str, dict[str, int]] = {
    "mini_val": {"samples": 81, "car_boxes": 3370},
    "mini_train": {"samples": 323, "car_boxes": 6298},
}


def run_cmd(
    cmd: list[str] | str,
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run a command with logging and clear error reporting."""
    printable = cmd if isinstance(cmd, str) else " ".join(cmd)
    print(f"[cmd] {printable}", flush=True)
    res = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        shell=isinstance(cmd, str),
        check=False,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )
    if check and res.returncode != 0:
        if capture:
            if res.stdout:
                print(f"[stdout tail]\n{res.stdout[-3000:]}", flush=True)
            if res.stderr:
                print(f"[stderr tail]\n{res.stderr[-3000:]}", flush=True)
        raise subprocess.CalledProcessError(
            res.returncode, cmd, output=res.stdout, stderr=res.stderr
        )
    return res


def sha256_file(path: Path) -> str:
    """Compute lowercase hex SHA-256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def detect_gpu_info() -> dict[str, Any]:
    """Collect GPU model, total VRAM, and driver via nvidia-smi."""
    info: dict[str, Any] = {"nvidia_smi": None, "gpu_name": "unknown", "vram_total_mib": None}
    res = run_cmd(
        ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
        check=False,
        capture=True,
    )
    if res.returncode == 0 and res.stdout.strip():
        lines = [ln.strip() for ln in res.stdout.strip().splitlines() if ln.strip()]
        info["nvidia_smi"] = lines
        parts = [p.strip() for p in lines[0].split(",")]
        if parts:
            info["gpu_name"] = parts[0]
        if len(parts) > 1:
            info["vram_total_mib"] = parts[1]
    else:
        info["error"] = (res.stderr or res.stdout or "").strip()
    print(f"[gpu] {json.dumps(info)}", flush=True)
    return info


def download_and_extract_nuscenes_mini(data_dir: Path, nusc_root_override: Path | None = None) -> Path:
    """Ensure v1.0-mini (with LIDAR_TOP sweeps required by CenterPoint) is available.

    Never downloads full v1.0-trainval sensor blobs by default.
    """
    if nusc_root_override is not None:
        sentinel = nusc_root_override / "v1.0-mini" / "scene.json"
        sweeps_dir = nusc_root_override / "sweeps" / "LIDAR_TOP"
        if not sentinel.is_file() or not sweeps_dir.is_dir():
            raise FileNotFoundError(
                f"--nusc-root {nusc_root_override} is missing v1.0-mini/scene.json or sweeps/LIDAR_TOP"
            )
        print(f"[data] Using user-provided nuScenes-mini at {nusc_root_override}", flush=True)
        return nusc_root_override

    nusc_root = data_dir / "nuscenes-mini"
    sentinel = nusc_root / "v1.0-mini" / "scene.json"
    sweeps_dir = nusc_root / "sweeps" / "LIDAR_TOP"
    if sentinel.is_file() and sweeps_dir.is_dir():
        print(f"[data] Reusing extracted nuScenes-mini at {nusc_root}", flush=True)
        return nusc_root

    data_dir.mkdir(parents=True, exist_ok=True)
    nusc_root.mkdir(parents=True, exist_ok=True)
    tgz_path = data_dir / "v1.0-mini.tgz"
    if not tgz_path.is_file():
        run_cmd(["wget", "-c", "-O", str(tgz_path), NUSCENES_MINI_URL])
    print(f"[data] Extracting {tgz_path} -> {nusc_root}", flush=True)
    run_cmd(["tar", "-xzf", str(tgz_path), "-C", str(nusc_root)])
    if not sentinel.is_file() or not sweeps_dir.is_dir():
        raise FileNotFoundError(f"Extraction incomplete under {nusc_root}")
    return nusc_root


def ensure_uv() -> str:
    uv_bin = shutil.which("uv")
    if uv_bin:
        return uv_bin
    run_cmd([sys.executable, "-m", "pip", "install", "-q", "uv"])
    uv_bin = shutil.which("uv")
    if not uv_bin:
        raise RuntimeError("Failed to install uv")
    return uv_bin


def build_pinned_mmdet3d_env(env_dir: Path) -> Path:
    """Build isolated Python 3.10 environment pinned to exact verified versions."""
    py_bin = env_dir / "bin" / "python"
    if py_bin.is_file():
        probe = run_cmd(
            [
                str(py_bin),
                "-c",
                "import numpy, torch, mmcv, mmdet, mmdet3d, nuscenes; "
                "assert numpy.__version__ == '1.26.4'; "
                "assert torch.__version__.startswith('2.1.2'); "
                "assert mmcv.__version__ == '2.1.0'; "
                "assert mmdet.__version__ == '3.2.0'; "
                "assert mmdet3d.__version__ == '1.4.0'; "
                "print('pinned env ok:', numpy.__version__, torch.__version__, mmcv.__version__, mmdet.__version__, mmdet3d.__version__)",
            ],
            check=False,
            capture=True,
        )
        if probe.returncode == 0:
            print(f"[env] Reusing pinned env: {probe.stdout.strip()}", flush=True)
            return py_bin

    uv_bin = ensure_uv()
    if env_dir.exists():
        shutil.rmtree(env_dir)
    run_cmd([uv_bin, "venv", str(env_dir), "--python", "3.10"])

    constraints = env_dir.parent / "constraints.txt"
    constraints.parent.mkdir(parents=True, exist_ok=True)
    constraints.write_text("numpy==1.26.4\nyapf==0.40.1\nsetuptools<70\n", encoding="utf-8")

    run_cmd([
        uv_bin, "pip", "install", "--python", str(py_bin), "-c", str(constraints),
        "torch==2.1.2", "torchvision==0.16.2",
        "--index-url", TORCH_INDEX_URL,
    ])
    run_cmd([
        uv_bin, "pip", "install", "--python", str(py_bin), "-c", str(constraints),
        "numpy==1.26.4", "scipy<1.13", "yapf==0.40.1", "setuptools<70",
        "pyyaml", "nuscenes-devkit==1.1.11", "numba==0.58.1",
        "mmengine==0.10.3", "mmdet==3.2.0",
    ])
    run_cmd([
        uv_bin, "pip", "install", "--python", str(py_bin), "-c", str(constraints),
        "mmcv==2.1.0", "-f", MMCV_FIND_LINKS,
    ])
    run_cmd([
        uv_bin, "pip", "install", "--python", str(py_bin), "-c", str(constraints),
        "mmdet3d==1.4.0",
    ])

    run_cmd([
        str(py_bin),
        "-c",
        (
            "import numpy, torch, mmcv, mmdet, mmdet3d, nuscenes; "
            "assert torch.cuda.is_available(), 'CUDA GPU runtime required'; "
            "print('env verified:', torch.__version__, torch.cuda.get_device_name(0), "
            "'numpy=', numpy.__version__, 'mmcv=', mmcv.__version__, "
            "'mmdet=', mmdet.__version__, 'mmdet3d=', mmdet3d.__version__)"
        ),
    ])
    return py_bin


def setup_mmdet3d_repo(work_dir: Path, nusc_root: Path) -> Path:
    repo_dir = work_dir / "mmdetection3d"
    if not (repo_dir / "tools" / "create_data.py").is_file():
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        run_cmd([
            "git", "clone", "--depth", "1", "--branch", "v1.4.0",
            "https://github.com/open-mmlab/mmdetection3d.git",
            str(repo_dir),
        ])
    data_link = repo_dir / "data" / "nuscenes"
    data_link.parent.mkdir(parents=True, exist_ok=True)
    if data_link.is_symlink() or data_link.exists():
        if data_link.is_symlink():
            data_link.unlink()
        elif data_link.is_dir():
            shutil.rmtree(data_link)
    data_link.symlink_to(nusc_root)
    return repo_dir


def create_nuscenes_infos(py_bin: Path, repo_dir: Path, nusc_root: Path) -> None:
    train_pkl = nusc_root / "nuscenes_infos_train.pkl"
    val_pkl = nusc_root / "nuscenes_infos_val.pkl"
    if train_pkl.is_file() and val_pkl.is_file():
        print("[data] Reusing existing nuscenes_infos_{train,val}.pkl", flush=True)
        return
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{repo_dir}:{env['PYTHONPATH']}" if env.get("PYTHONPATH") else str(repo_dir)
    run_cmd(
        [
            str(py_bin),
            "tools/create_data.py",
            "nuscenes",
            "--root-path", "./data/nuscenes",
            "--out-dir", "./data/nuscenes",
            "--extra-tag", "nuscenes",
            "--version", "v1.0-mini",
        ],
        cwd=repo_dir,
        env=env,
        capture=True,
    )
    if not train_pkl.is_file() or not val_pkl.is_file():
        raise FileNotFoundError("create_data.py did not produce nuscenes_infos_{train,val}.pkl")


def resolve_and_verify_checkpoint(
    py_bin: Path,
    repo_dir: Path,
    *,
    expected_sha256: str = EXPECTED_CHECKPOINT_SHA256,
) -> tuple[str, Path, str]:
    """Download CenterPoint checkpoint from metafile.yml and strictly verify SHA-256."""
    meta_path = repo_dir / "configs" / "centerpoint" / "metafile.yml"
    code = (
        "import yaml; "
        f"meta = yaml.safe_load(open({str(meta_path)!r})); "
        f"matches = [m for m in meta.get('Models', []) if m.get('Name') == {PRIMARY_CONFIG_NAME!r}]; "
        "assert matches, 'Primary CenterPoint model not found in metafile.yml'; "
        "print(matches[0]['Weights'])"
    )
    res = run_cmd([str(py_bin), "-c", code], capture=True)
    ckpt_url = res.stdout.strip().splitlines()[-1].strip()
    ckpt_dir = repo_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = ckpt_dir / Path(ckpt_url).name
    if not ckpt_path.is_file():
        run_cmd(["wget", "-c", "-O", str(ckpt_path), ckpt_url])
    actual_sha = sha256_file(ckpt_path)
    if actual_sha != expected_sha256:
        raise RuntimeError(
            f"Checkpoint SHA-256 mismatch for {ckpt_path.name}: "
            f"got {actual_sha}, expected {expected_sha256}"
        )
    print(f"[ckpt] Verified {ckpt_path.name} sha256={actual_sha}", flush=True)
    return ckpt_url, ckpt_path, actual_sha


def build_per_scene_info_pickle(
    py_bin: Path,
    nusc_root: Path,
    scene_name: str,
    split: str,
    sample_tokens: list[str],
    out_pkl: Path,
) -> Path:
    """Slice official nuscenes_infos_{val,train}.pkl to one scene for resumable per-scene inference."""
    src_pkl = nusc_root / ("nuscenes_infos_val.pkl" if split == "mini_val" else "nuscenes_infos_train.pkl")
    out_pkl.parent.mkdir(parents=True, exist_ok=True)
    code = f"""
import pickle
from pathlib import Path

src = pickle.loads(Path({str(src_pkl)!r}).read_bytes())
wanted = set({sample_tokens!r})
order = {{tok: idx for idx, tok in enumerate({sample_tokens!r})}}
if isinstance(src, dict) and 'data_list' in src:
    filtered = [item for item in src['data_list'] if item.get('token') in wanted]
    filtered.sort(key=lambda item: order[item['token']])
    assert len(filtered) == len(wanted), f"Expected {{len(wanted)}} infos for {scene_name}, got {{len(filtered)}}"
    sliced = {{'metainfo': src.get('metainfo', {{}}), 'data_list': filtered}}
else:
    raise RuntimeError('Unexpected nuscenes_infos pickle structure')
Path({str(out_pkl)!r}).write_bytes(pickle.dumps(sliced))
print(f'[slice] {scene_name}: {{len(filtered)}} samples -> {out_pkl.name}')
"""
    run_cmd([str(py_bin), "-c", code], capture=True)
    return out_pkl


def run_single_scene_inference_with_vram(
    py_bin: Path,
    repo_dir: Path,
    ckpt_path: Path,
    scene_info_pkl: Path,
    scene_name: str,
    scene_work_dir: Path,
) -> tuple[Path, dict[str, Any]]:
    """Run MMDet3D CenterPoint on one scene and record wall-clock latency and peak GPU VRAM."""
    if scene_work_dir.exists():
        shutil.rmtree(scene_work_dir)
    scene_work_dir.mkdir(parents=True, exist_ok=True)
    prefix_dir = scene_work_dir / "nusc_out"
    prefix_dir.mkdir(parents=True, exist_ok=True)

    runner_code = f"""
import json, time
from pathlib import Path
import torch
from mmengine.config import Config
from mmengine.runner import Runner

cfg = Config.fromfile({PRIMARY_CONFIG_REL!r})
cfg.work_dir = {str(scene_work_dir / 'work')!r}
cfg.load_from = {str(ckpt_path)!r}
cfg.test_dataloader.dataset.ann_file = {str(scene_info_pkl)!r}
cfg.test_dataloader.num_workers = 2
cfg.test_evaluator.ann_file = {str(scene_info_pkl)!r}
cfg.test_evaluator.jsonfile_prefix = {str(prefix_dir)!r}
cfg.test_evaluator.format_only = True

torch.cuda.empty_cache()
torch.cuda.reset_peak_memory_stats()
t0 = time.perf_counter()
runner = Runner.from_cfg(cfg)
runner.test()
torch.cuda.synchronize()
elapsed_s = time.perf_counter() - t0
peak_alloc_mb = torch.cuda.max_memory_allocated() / (1024.0 * 1024.0)
peak_reserved_mb = torch.cuda.max_memory_reserved() / (1024.0 * 1024.0)
print('SCENE_PERF_JSON=' + json.dumps({{
    'scene_name': {scene_name!r},
    'elapsed_s': round(elapsed_s, 3),
    'peak_vram_allocated_mb': round(peak_alloc_mb, 2),
    'peak_vram_reserved_mb': round(peak_reserved_mb, 2),
}}))
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{repo_dir}:{env['PYTHONPATH']}" if env.get("PYTHONPATH") else str(repo_dir)
    res = run_cmd([str(py_bin), "-c", runner_code], cwd=repo_dir, env=env, capture=True)
    perf: dict[str, Any] = {"scene_name": scene_name}
    for ln in res.stdout.splitlines():
        if ln.startswith("SCENE_PERF_JSON="):
            perf = json.loads(ln.split("=", 1)[1])

    candidates = sorted(prefix_dir.rglob("results_nusc.json"))
    if not candidates:
        raise FileNotFoundError(f"Missing results_nusc.json for {scene_name} under {prefix_dir}")
    return candidates[0], perf


def export_allclass_scene_gz(
    results_json: Path,
    sample_tokens: list[str],
    out_gz_path: Path,
    *,
    score_threshold: float = SCORE_THRESHOLD,
) -> dict[str, Any]:
    """Export ALL 10 native CenterPoint classes (score >= score_threshold) for one scene."""
    raw = json.loads(results_json.read_text(encoding="utf-8"))
    results_by_token = raw["results"] if isinstance(raw, dict) and "results" in raw else raw

    allowed = set(NATIVE_CENTERPOINT_CLASSES)
    exported: dict[str, list[dict[str, Any]]] = {}
    counts_by_class: dict[str, int] = {c: 0 for c in NATIVE_CENTERPOINT_CLASSES}
    total_raw = 0
    total_kept = 0

    for token in sample_tokens:
        dets = results_by_token.get(token, [])
        total_raw += len(dets)
        kept: list[dict[str, Any]] = []
        for d in dets:
            name = str(d.get("detection_name", "")).strip()
            score = float(d.get("detection_score", 0.0))
            if name not in allowed or score < score_threshold:
                continue
            trans = [float(x) for x in d["translation"]]
            size = [float(x) for x in d["size"]]
            rot = [float(x) for x in d["rotation"]]
            vel = [float(x) for x in d.get("velocity", [0.0, 0.0])]
            vals = trans + size + rot + vel + [score]
            if not all(math.isfinite(v) for v in vals):
                continue
            if len(trans) != 3 or len(size) != 3 or len(rot) != 4 or len(vel) != 2:
                continue
            kept.append(
                {
                    "sample_token": token,
                    "translation": trans,
                    "size": size,
                    "rotation": rot,
                    "velocity": vel,
                    "detection_name": name,
                    "detection_score": score,
                }
            )
            counts_by_class[name] = counts_by_class.get(name, 0) + 1
        kept.sort(key=lambda r: (-r["detection_score"], r["detection_name"]))
        exported[token] = kept
        total_kept += len(kept)

    out_gz_path.parent.mkdir(parents=True, exist_ok=True)
    payload_bytes = json.dumps(exported, separators=(",", ":")).encode("utf-8")
    with gzip.open(out_gz_path, "wb", compresslevel=9) as gz:
        gz.write(payload_bytes)

    return {
        "filename": out_gz_path.name,
        "sha256": sha256_file(out_gz_path),
        "bytes": out_gz_path.stat().st_size,
        "num_samples": len(sample_tokens),
        "total_raw_dets": total_raw,
        "total_kept_dets": total_kept,
        "counts_by_class": counts_by_class,
        "score_threshold": score_threshold,
    }


def load_resume_manifest(path: Path) -> dict[str, Any]:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"completed_scenes": {}}


def save_resume_manifest(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def merge_per_scene_exports(
    manifest: dict[str, Any],
    per_scene_dir: Path,
    export_dir: Path,
) -> dict[str, Any]:
    """Merge completed per-scene all-class .json.gz files and verify car-subset parity."""
    merged_all: dict[str, list[dict[str, Any]]] = {}
    merged_val: dict[str, list[dict[str, Any]]] = {}
    merged_train: dict[str, list[dict[str, Any]]] = {}
    class_totals: dict[str, int] = {c: 0 for c in NATIVE_CENTERPOINT_CLASSES}
    car_counts_by_split = {"mini_val": 0, "mini_train": 0}
    sample_counts_by_split = {"mini_val": 0, "mini_train": 0}
    per_scene_parity: dict[str, dict[str, Any]] = {}

    for sc in manifest["scenes"]:
        sname = sc["scene_name"]
        split = sc["split"]
        sc_path = per_scene_dir / f"{sname}_allclass_dets.json.gz"
        if not sc_path.is_file():
            continue
        with gzip.open(sc_path, "rt", encoding="utf-8") as fh:
            sc_data = json.load(fh)
        sc_car = 0
        for tok in sc["sample_tokens"]:
            dets = sc_data.get(tok, [])
            merged_all[tok] = dets
            if split == "mini_val":
                merged_val[tok] = dets
            else:
                merged_train[tok] = dets
            sample_counts_by_split[split] += 1
            for d in dets:
                cname = d["detection_name"]
                class_totals[cname] = class_totals.get(cname, 0) + 1
                if cname == "car":
                    sc_car += 1
                    car_counts_by_split[split] += 1
        exp_car = int(sc["khoa_car_parity_expected_boxes"])
        per_scene_parity[sname] = {
            "split": split,
            "actual_car_boxes": sc_car,
            "expected_car_boxes": exp_car,
            "delta": sc_car - exp_car,
            "exact_match": sc_car == exp_car,
        }

    def _write_gz(path: Path, payload: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        with gzip.open(path, "wb", compresslevel=9) as gz:
            gz.write(raw)
        return {
            "path": str(path),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "num_samples": len(payload),
            "total_dets": sum(len(v) for v in payload.values()),
        }

    out_files = {
        "mini_allclass_dets.json.gz": _write_gz(export_dir / "mini_allclass_dets.json.gz", merged_all),
        "mini_val_allclass_dets.json.gz": _write_gz(export_dir / "mini_val_allclass_dets.json.gz", merged_val),
        "mini_train_allclass_dets.json.gz": _write_gz(export_dir / "mini_train_allclass_dets.json.gz", merged_train),
    }

    val_parity_ok = (
        sample_counts_by_split["mini_val"] == EXPECTED_CAR_PARITY["mini_val"]["samples"]
        and car_counts_by_split["mini_val"] == EXPECTED_CAR_PARITY["mini_val"]["car_boxes"]
    )
    train_parity_ok = (
        sample_counts_by_split["mini_train"] == EXPECTED_CAR_PARITY["mini_train"]["samples"]
        and car_counts_by_split["mini_train"] == EXPECTED_CAR_PARITY["mini_train"]["car_boxes"]
    )
    return {
        "files": out_files,
        "counts_by_class": class_totals,
        "car_subset_parity": {
            "mini_val": {
                "samples": sample_counts_by_split["mini_val"],
                "expected_samples": EXPECTED_CAR_PARITY["mini_val"]["samples"],
                "car_boxes": car_counts_by_split["mini_val"],
                "expected_car_boxes": EXPECTED_CAR_PARITY["mini_val"]["car_boxes"],
                "exact_match": val_parity_ok,
            },
            "mini_train": {
                "samples": sample_counts_by_split["mini_train"],
                "expected_samples": EXPECTED_CAR_PARITY["mini_train"]["samples"],
                "car_boxes": car_counts_by_split["mini_train"],
                "expected_car_boxes": EXPECTED_CAR_PARITY["mini_train"]["car_boxes"],
                "exact_match": train_parity_ok,
            },
            "all_splits_exact_match": bool(val_parity_ok and train_parity_ok),
            "per_scene": per_scene_parity,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Resumable Colab GPU all-10-class CenterPoint inference for nuScenes v1.0-mini."
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path(__file__).resolve().parent / "scene_manifest_mini10.json",
        help="Path to scene_manifest_mini10.json.",
    )
    parser.add_argument("--work-dir", type=Path, default=Path("/content/g05_allclass_work"))
    parser.add_argument(
        "--export-dir",
        type=Path,
        default=Path("/content/g05_allclass_exports"),
        help="Persistent export dir (point to Google Drive to resume across Colab disconnects).",
    )
    parser.add_argument(
        "--nusc-root",
        type=Path,
        default=None,
        help="Optional pre-extracted nuScenes-mini root (must contain v1.0-mini/ and sweeps/LIDAR_TOP/).",
    )
    parser.add_argument(
        "--scenes",
        nargs="*",
        default=None,
        help="Optional subset of scene names to process (default: all 10 scenes in manifest).",
    )
    parser.add_argument("--force", action="store_true", help="Re-run scenes even if SHA-256 matches resume manifest.")
    args = parser.parse_args()

    t_start = time.time()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    gpu_info = detect_gpu_info()

    data_dir = args.work_dir / "data"
    env_dir = args.work_dir / "mmdet3d_env"
    slice_dir = args.work_dir / "per_scene_infos"
    run_dir = args.work_dir / "per_scene_runs"
    per_scene_export_dir = args.export_dir / "per_scene"
    resume_path = args.export_dir / "resume_manifest.json"
    args.export_dir.mkdir(parents=True, exist_ok=True)
    per_scene_export_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    nusc_root = download_and_extract_nuscenes_mini(data_dir, args.nusc_root)
    download_s = round(time.time() - t0, 2)

    t1 = time.time()
    py_bin = build_pinned_mmdet3d_env(env_dir)
    env_s = round(time.time() - t1, 2)

    repo_dir = setup_mmdet3d_repo(args.work_dir, nusc_root)

    t2 = time.time()
    create_nuscenes_infos(py_bin, repo_dir, nusc_root)
    create_data_s = round(time.time() - t2, 2)

    ckpt_url, ckpt_path, ckpt_sha = resolve_and_verify_checkpoint(
        py_bin, repo_dir, expected_sha256=manifest.get("checkpoint_sha256", EXPECTED_CHECKPOINT_SHA256)
    )

    resume_state = load_resume_manifest(resume_path)
    completed = resume_state.setdefault("completed_scenes", {})
    selected_set = set(args.scenes) if args.scenes else None

    scenes_to_run = [
        sc for sc in manifest["scenes"]
        if selected_set is None or sc["scene_name"] in selected_set
    ]

    skipped_scenes: list[str] = []
    executed_scenes: list[str] = []
    for sc in scenes_to_run:
        sname = sc["scene_name"]
        out_gz = per_scene_export_dir / f"{sname}_allclass_dets.json.gz"
        prev = completed.get(sname)
        if (
            not args.force
            and prev is not None
            and out_gz.is_file()
            and sha256_file(out_gz) == prev.get("sha256")
        ):
            print(f"[resume] Skipping completed {sname} (sha256 verified: {prev['sha256'][:12]}...)", flush=True)
            skipped_scenes.append(sname)
            continue

        print(f"[scene] Running CenterPoint all-10-class on {sname} ({sc['nbr_samples']} samples)...", flush=True)
        info_pkl = build_per_scene_info_pickle(
            py_bin,
            nusc_root,
            sname,
            sc["split"],
            sc["sample_tokens"],
            slice_dir / f"{sname}_infos.pkl",
        )
        results_json, perf = run_single_scene_inference_with_vram(
            py_bin,
            repo_dir,
            ckpt_path,
            info_pkl,
            sname,
            run_dir / sname,
        )
        export_stats = export_allclass_scene_gz(
            results_json,
            sc["sample_tokens"],
            out_gz,
            score_threshold=SCORE_THRESHOLD,
        )
        entry = {
            "scene_name": sname,
            "scene_token": sc["scene_token"],
            "split": sc["split"],
            **export_stats,
            "perf": perf,
            "completed_at_epoch": round(time.time(), 2),
        }
        completed[sname] = entry
        save_resume_manifest(resume_path, resume_state)
        executed_scenes.append(sname)
        print(
            f"[scene] Completed {sname}: kept={export_stats['total_kept_dets']} "
            f"(car={export_stats['counts_by_class'].get('car', 0)} vs expected {sc['khoa_car_parity_expected_boxes']}) "
            f"elapsed={perf.get('elapsed_s')}s peak_vram_alloc={perf.get('peak_vram_allocated_mb')}MB",
            flush=True,
        )

    merged_summary = merge_per_scene_exports(manifest, per_scene_export_dir, args.export_dir)

    # Capacity planning telemetry across completed scenes
    scene_perfs = [v.get("perf", {}) for v in completed.values() if isinstance(v.get("perf"), dict)]
    total_infer_s = sum(float(p.get("elapsed_s", 0.0)) for p in scene_perfs)
    total_frames = sum(int(v.get("num_samples", 0)) for v in completed.values())
    sec_per_frame = (total_infer_s / total_frames) if total_frames > 0 else 0.0
    max_vram_alloc_mb = max((float(p.get("peak_vram_allocated_mb", 0.0)) for p in scene_perfs), default=0.0)
    max_vram_res_mb = max((float(p.get("peak_vram_reserved_mb", 0.0)) for p in scene_perfs), default=0.0)

    capacity_planning = {
        "measured_frames": total_frames,
        "measured_infer_s": round(total_infer_s, 2),
        "seconds_per_frame": round(sec_per_frame, 4),
        "peak_vram_allocated_mb": round(max_vram_alloc_mb, 2),
        "peak_vram_reserved_mb": round(max_vram_res_mb, 2),
        "projected_10_mini_scenes_min": round((sec_per_frame * 404.0) / 60.0, 2),
        "projected_150_val_scenes_min": round((sec_per_frame * 6019.0) / 60.0, 2),
        "projected_850_trainval_scenes_hr": round((sec_per_frame * 34149.0) / 3600.0, 2),
    }

    provenance = {
        "pipeline_version": "g05-allclass-centerpoint-colab-1.0",
        "model_id": PRIMARY_CONFIG_NAME,
        "config": PRIMARY_CONFIG_REL,
        "checkpoint_url": ckpt_url,
        "checkpoint_sha256": ckpt_sha,
        "checkpoint_sha256_verified": True,
        "pinned_environment": manifest.get("pinned_environment"),
        "native_detector_classes": list(NATIVE_CENTERPOINT_CLASSES),
        "score_threshold": SCORE_THRESHOLD,
        "gpu": gpu_info,
        "timings_s": {
            "download_extract_s": download_s,
            "env_setup_s": env_s,
            "create_data_s": create_data_s,
            "total_wall_s": round(time.time() - t_start, 2),
        },
        "executed_scenes": executed_scenes,
        "skipped_scenes_resumed": skipped_scenes,
        "capacity_planning": capacity_planning,
        "merged": merged_summary,
        "local_import_commands": {
            "import_detections": (
                "python3 -m n1_02b import-detections "
                "--file <LOCAL_PATH>/mini_allclass_dets.json.gz "
                f"--model-id {PRIMARY_CONFIG_NAME} "
                f"--checkpoint-sha256 {ckpt_sha} "
                "--db artifacts/outputs/G05-Studio-Production/db/studio_production_demo.sqlite3"
            ),
            "import_prelabels_compat": (
                "python3 -m n1_02b import-prelabels "
                "--file <LOCAL_PATH>/mini_allclass_dets.json.gz "
                "--mode merge --min-score 0.05 "
                "--db artifacts/outputs/G05-Studio-Production/db/studio_production_demo.sqlite3"
            ),
        },
    }
    prov_path = args.export_dir / "provenance_allclass.json"
    prov_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(f"[done] Wrote {prov_path} (sha256={sha256_file(prov_path)})", flush=True)
    print(f"[parity] {json.dumps(merged_summary['car_subset_parity'], indent=2)}", flush=True)
    print(f"[capacity] {json.dumps(capacity_planning, indent=2)}", flush=True)


if __name__ == "__main__":
    main()
