# Production Pipeline & Architecture Reference

## 1. End-to-End 5-Stage Pipeline

```mermaid
flowchart LR
    A["1. Ingest & Pre-label<br/>(nuScenes + detector JSON)"] --> B["2. Task Queue<br/>(todo / pre_labeled)"]
    B --> C["3. Labeling Studio<br/>(keyframes, auto-interp, propagate)"]
    C --> D["4. QA/QC Review<br/>(Auto-QC + structured issues)"]
    D -->|Request Rework| C
    D -->|Approve| E["5. Release & Export<br/>(standard / nuScenes / audit + SHA-256)"]
```

## 2. Task State Machine

```mermaid
stateDiagram-v2
    [*] --> todo: Ingest scene
    todo --> pre_labeled: Import pre-labels
    todo --> in_labeling: Claim / first edit
    pre_labeled --> in_labeling: Claim / first edit
    in_labeling --> pre_labeled: Unclaim (only prelabels)
    in_labeling --> todo: Unclaim (no prelabels)
    in_labeling --> in_qa: Submit to QA
    in_qa --> approved: Reviewer Approve (0 open blockers)
    in_qa --> rework: Reviewer Request Rework
    rework --> in_qa: Resubmit to QA (0 open blockers)
    approved --> exported: Reviewer Release Export
    approved --> rework: Reopen (reason required)
    exported --> rework: Reopen (reason required)
```

- **Optimistic locking:** mọi thao tác ghi đều kiểm tra `base_revision` (trả `HTTP 409 revision_conflict` khi lệch revision).
- **Status lock:** scene ở trạng thái `in_qa`, `approved`, hoặc `exported` khoá sửa box/track (`HTTP 409 scene_locked_in_status`).

## 3. Canonical 8-Class Taxonomy

| Class | nuScenes Category | Default Size `[w, l, h]` (m) | Rigid | Max Speed (m/s) |
|---|---|---|---|---|
| `car` | `vehicle.car` | `[1.92, 4.62, 1.72]` | Yes | `38.0` |
| `truck` | `vehicle.truck` | `[2.50, 7.20, 2.95]` | Yes | `32.0` |
| `bus` | `vehicle.bus.rigid` | `[2.90, 11.20, 3.35]` | Yes | `28.0` |
| `pedestrian` | `human.pedestrian.adult` | `[0.68, 0.72, 1.76]` | No | `8.5` |
| `motorcycle` | `vehicle.motorcycle` | `[0.80, 2.15, 1.50]` | Yes | `35.0` |
| `bicycle` | `vehicle.bicycle` | `[0.65, 1.75, 1.35]` | Yes | `15.0` |
| `barrier` | `movable_object.barrier` | `[2.45, 0.55, 1.00]` | Yes | `2.0` |
| `traffic_cone` | `movable_object.trafficcone` | `[0.42, 0.42, 1.05]` | Yes | `2.0` |

## 4. REST API Reference

| Method & Path | Purpose |
|---|---|
| `GET /api/health` | Liveness + SQLite scene count |
| `GET /api/taxonomy` | 8 classes + workflow/issue/role enums |
| `GET /api/batches`, `GET /api/scenes` | Batch list & filtered scene queue (`status`, `batch_id`, `assignee`, `q`) |
| `POST /api/ingest/sample`, `POST /api/ingest/nuscenes` | Load built-in sample or register nuScenes folder |
| `POST /api/prelabels`, `POST /api/scenes/{token}/prelabels` | Import pre-label JSON (`merge`, `replace_prelabels`, `replace_all`) |
| `GET /api/scenes/{token}`, `PATCH /api/scenes/{token}` | Scene metadata, frames, track summaries, issues, metrics, settings |
| `POST /api/scenes/{token}/workflow` | `claim`, `unclaim`, `submit_qa`, `approve`, `request_rework`, `reopen` |
| `GET /api/scenes/{token}/frames/{idx}` | Decimated LiDAR XYZ, boxes (Global + LiDAR), trajectories, issues |
| `GET /api/scenes/{token}/frames/{idx}/points3d` | Flat Float32-compatible `points_xyz` array |
| `GET /api/scenes/{token}/frames/{idx}/camera/{channel}` | Optional synchronized camera image |
| `POST /api/scenes/{token}/boxes` | Create/update keyframe + auto-interpolate interior frames |
| `DELETE /api/scenes/{token}/boxes/{idx}/{track_id}` | Delete box + clean orphaned interpolated boxes |
| `POST /api/scenes/{token}/tracks/op` | `propagate`, `interpolate`, `sync_size`, `set_class`, `accept_prelabels`, `truncate`, `split`, `merge`, `delete_track` |
| `POST /api/scenes/{token}/undo` | Transactional undo (last 30 snapshots per scene) |
| `GET /api/scenes/{token}/qc` | Label-free Auto-QC warnings (`?check_points=1` optional) |
| `GET / POST /api/scenes/{token}/issues`, `PATCH /api/scenes/{token}/issues/{id}` | QA issue tracking (`open`, `resolved`, `wontfix`) |
| `GET /api/scenes/{token}/events` | Immutable audit trail |
| `GET /api/scenes/{token}/export`, `POST /api/scenes/{token}/release` | Preview or lock & release export (`standard`, `nuscenes`, `audit`) + SHA-256 |

## 5. Pre-label JSON Schemas

### Format A: Standard Batch / Scene JSON

```json
{
  "scenes": {
    "sample-urban-intersection": [
      {
        "frame_index": 0,
        "track_id": "car-lead-01",
        "class_name": "car",
        "frame": "global",
        "center_xyz": [18.0, -0.3, 0.86],
        "size_wlh": [1.92, 4.62, 1.72],
        "rotation_wxyz": [1.0, 0.0, 0.0, 0.0],
        "score": 0.91
      }
    ]
  }
}
```

Cũng hỗ trợ `{"annotations": [...]}` hoặc mảng `[...]` kèm `frame: "lidar"`, `yaw_deg` hoặc `yaw_rad`.

### Format B: nuScenes Tracking / Detection `results` JSON

```json
{
  "results": {
    "<sample_token>": [
      {
        "sample_token": "<sample_token>",
        "translation": [18.0, -0.3, 0.86],
        "size": [1.92, 4.62, 1.72],
        "rotation": [1.0, 0.0, 0.0, 0.0],
        "tracking_id": "car-001",
        "tracking_name": "car",
        "tracking_score": 0.91
      }
    ]
  }
}
```

## 6. Label-Free Auto-QC Rules

| Code | Severity | Trigger |
|---|---|---|
| `speed_jump` | `warning` / `error` | Implied XY speed between consecutive track frames exceeds `class.max_speed_mps` (`1.5x` = `error`) |
| `yaw_jump` | `warning` | Heading rate between consecutive frames exceeds `75 deg/s` |
| `size_drift` | `warning` | Rigid class box dimension deviates from track median by `> 0.35 m` |
| `box_overlap` | `error` | Two tracks in the same frame have `oriented_bev_iou > 0.30` |
| `unreviewed_prelabel` | `info` | Track still contains `source == "prelabel"` boxes |
| `short_track` | `info` | Single-frame track in a scene with `>= 4` frames |
| `low_lidar_points` | `info` | `< 3` LiDAR points inside box when `check_points=1` |

## 7. Keyboard Shortcuts (Studio)

| Key | Action |
|---|---|
| `A` / `D` or `Left` / `Right` | Previous / Next frame |
| `[` / `]` | Jump to previous / next keyframe on selected track |
| `K` | Open a draft from an existing anchor or confirm the current box |
| `Q` / `O` | Toggle occlusion / mark outside or reappear |
| `Space` | Play / Pause timeline |
| `V` / `N` / `I` | Select / Draw Box / Pin QA Issue tool |
| `W` / `S` | Propagate selected track forward / backward |
| `R` | Reset camera views |
| `Ctrl/Cmd + Z` | Undo last mutation |
| `Delete` / `Backspace` | Delete box at current frame |
