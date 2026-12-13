# G05 Studio — Resumable Colab GPU All-10-Class CenterPoint Pre-Labeling Guide

This package runs the verified pretrained MMDet3D `v1.4.0` CenterPoint checkpoint (`657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0`) across all 10 `v1.0-mini` scenes on a Google Colab GPU and exports **all 10 native CenterPoint classes** (`score >= 0.05`) without discarding non-car categories.

> **Why this run is needed:** Khoa's verified local files (`mini_val_car_dets.json.gz`, `mini_train_car_dets.json.gz`) were filtered to `detection_name == "car"` on Colab prior to download (`3,370` mini_val / `6,298` mini_train car boxes kept from `38,802` raw detections). No local unfiltered `results_nusc.json` exists, and local `work/nuscenes-mini` has `0/3,531` LiDAR sweeps. This single resumable Colab job downloads `v1.0-mini.tgz` (with sweeps) only — **no full `v1.0-trainval` sensor download is performed by default**.

---

## 1. Files Included in This Package

| File | Purpose |
|---|---|
| `G05_AllClass_CenterPoint_Prelabel.ipynb` | Self-contained English Colab notebook (pilot cell, resumable full run, parity audit, download) |
| `run_allclass_centerpoint_colab.py` | Resumable CLI runner with pinned Python 3.10 venv, SHA-256 verification, per-scene checkpoints, and VRAM/latency telemetry |
| `scene_manifest_mini10.json` | Exact manifest of all 10 `v1.0-mini` scenes (`404` samples), official split tags (`mini_train` / `mini_val`), and per-scene Khoa car parity targets |
| `COLAB_INSTRUCTIONS.md` | This guide |

---

## 2. Pinned Environment & Verified Checkpoint

- **Python**: `3.10` (isolated `uv` venv created automatically by `run_allclass_centerpoint_colab.py`)
- **Packages**:
  - `torch==2.1.2` + `torchvision==0.16.2` (`cu121`)
  - `mmcv==2.1.0` (`cu121/torch2.1` prebuilt wheel)
  - `mmdet==3.2.0`
  - `mmdet3d==1.4.0`
  - `nuscenes-devkit==1.1.11`
  - `numpy==1.26.4`
- **Model Config**: `configs/centerpoint/centerpoint_voxel0075_second_secfpn_head-dcn-circlenms_8xb4-cyclic-20e_nus-3d.py`
- **Checkpoint SHA-256**: `657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0`
- **Exported Native Detector Classes (10)**:
  `car`, `truck`, `bus`, `trailer`, `construction_vehicle`, `pedestrian`, `motorcycle`, `bicycle`, `traffic_cone`, `barrier`
  - **Hard Taxonomy Rule**: Coarse parent labels `pedestrian` and `bus` are exported verbatim as `pedestrian` and `bus` (`granularity="detector_coarse"`). Fine subtypes (`human.pedestrian.adult`, `vehicle.bus.rigid`, etc.) are **never** invented automatically.
  - The 9 nuScenes categories outside CenterPoint's 10-class head (`animal`, `human.pedestrian.{personal_mobility,stroller,wheelchair}`, `movable_object.{debris,pushable_pullable}`, `static_object.bicycle_rack`, `vehicle.emergency.{ambulance,police}`) are handled locally via manual Studio creation/editing and pure-stdlib class-agnostic LiDAR proposals (`proposal.class_agnostic`, marked `needs_categorization`).

---

## 3. Step-by-Step Colab Execution

1. Open [Google Colab](https://colab.research.google.com/) and upload `G05_AllClass_CenterPoint_Prelabel.ipynb`.
2. Set runtime to GPU: **Runtime -> Change runtime type -> T4 GPU** (L4 / A100 also supported).
3. Run **Cell 1** to verify `nvidia-smi` and optionally mount Google Drive (`EXPORT_DIR = /content/drive/MyDrive/g05_allclass_exports` so progress survives disconnects).
4. Run **Cell 2** and upload `run_allclass_centerpoint_colab.py` and `scene_manifest_mini10.json` into `/content/g05_colab_kit/`.
5. *(Recommended)* Run **Cell 3 (1-Scene Pilot)** on `scene-0103` (`40` samples):
   - Verifies checkpoint SHA-256 (`657f67e049c4...`).
   - Verifies `car` count matches Khoa's baseline (`1,356` boxes on `scene-0103`).
   - Measures real GPU latency (`s/frame`) and peak VRAM (`MiB`) for capacity planning.
6. Run **Cell 4 (Full Resumable 10-Scene Run)**:
   - Skips `scene-0103` automatically (already SHA-256 verified in `resume_manifest.json`) and processes the remaining 9 scenes.
   - If Colab disconnects mid-run, simply reconnect and re-run **Cell 4** — completed scenes whose `per_scene/<scene_name>_allclass_dets.json.gz` matches its SHA-256 in `resume_manifest.json` are skipped cleanly.
7. Run **Cell 5 (Parity & Capacity Report)**:
   - Confirms exact car-subset parity:
     - `mini_val` (`scene-0103`, `scene-0916`): **81 samples / 3,370 car boxes**
     - `mini_train` (8 scenes): **323 samples / 6,298 car boxes**
   - Prints per-class counts for all 10 native detector classes and extrapolated GPU capacity projections (`10 mini` / `150 val` / `850 trainval` scenes).
8. Run **Cell 6** to download `mini_allclass_dets.json.gz` and `provenance_allclass.json` to your local Mac (e.g., `artifacts/outputs/G05-Studio-Production/colab/`).

---

## 4. Exact Local Merge & Idempotent Import Commands

Once `mini_allclass_dets.json.gz` is downloaded to your Mac, run from `artifacts/work/g05-studio-production`:

```bash
# Primary versioned, idempotent detection import (audited via import_ledger; safe to run twice!)
/opt/anaconda3/bin/python3 -B -m n1_02b import-detections \
  --file artifacts/outputs/G05-Studio-Production/colab/mini_allclass_dets.json.gz \
  --model-id centerpoint_voxel0075_second_secfpn_head-dcn-circlenms_8xb4-cyclic-20e_nus-3d \
  --checkpoint-sha256 657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0 \
  --min-score 0.05 \
  --db artifacts/outputs/G05-Studio-Production/db/studio_production_demo.sqlite3
```

Legacy prelabel merge compatibility command (if importing into a separate test database):

```bash
/opt/anaconda3/bin/python3 -B -m n1_02b import-prelabels \
  --file artifacts/outputs/G05-Studio-Production/colab/mini_allclass_dets.json.gz \
  --mode merge \
  --min-score 0.05 \
  --db artifacts/outputs/G05-Studio-Production/db/studio_production_demo.sqlite3
```

Running `import-detections` twice with the same file, model ID, checkpoint SHA-256, and taxonomy version is idempotent (`0` duplicate boxes created on the second run). Confirmed human `keyframe` anchors are never overwritten.
