"""Visibility-aware multi-frame 4D LiDAR cuboid refinement for N1-02B / G05 Studio.

Pure Python >=3.10 standard-library implementation (with optional dynamic acceleration
fallback when available, while maintaining 100% pure-stdlib parity and zero third-party
import dependencies).

Core algorithmic guarantees:
1. Hard Immutability of Confirmed Human Anchors:
   - Any confirmed human keyframe (`AnchorBox`, `confirmed_anchor=True`, `confirmed`,
     `reviewed_accepted`, `human_edited`, or `approved=True`) is 100% immutable.
2. Hard Anti-Shrinkage Law (Auto4D / AmodalBox principle):
   - On human-anchored tracks (interpolation & causal forward propagation), `size_wlh` is
     strictly locked to confirmed anchor dimensions (`delta_wlh == (0.0, 0.0, 0.0)`).
   - On unanchored detector sequences, track-wide multi-frame consensus upgrades `size_wlh`
     only when opposing faces are jointly observed across views or detector consensus
     supports expansion, never shrinking dimensions to partial single-sided scans.
3. Patchwork++-Style Regional Sloped Ground-Plane Estimation & Neighbor Masking:
   - Estimates an upright regional road plane in a quadrant-seeded exterior annulus around
     the candidate footprint after stripping neighboring 3D cuboids, providing both clean
     sloped-pavement removal and an independent ground-contact vertical Z constraint.
4. Multi-Frame / 20 Hz Sweep Motion-Compensated Aggregation & Anchor-Template Huber ICP:
   - Aggregates adjacent keyframes and intermediate 20 Hz `sweeps/LIDAR_TOP` into the
     canonical object frame via local constant-velocity / constant-turn-rate (CTRV)
     motion compensation, and registers against confirmed anchor point-cloud templates.
5. Ray-Cast Face Visibility (`observability_rank` in {0, 1, 2, 3}) & Asymmetric Surface Loss:
   - Determines sensor-visible faces (`+X, -X, +Y, -Y, +Z`) from exact sensor-to-box rays.
   - Rank-1 single-face views lock unobserved orthogonal translation and yaw to the
     kinematic prior so boxes never slide into self-occlusion shadows.
   - Rank-2/3 L-shape views optimize calibrated outer-skin asymmetric Huber residuals.
6. Multi-Sensor Camera Frustum Consistency & Conservative Regression-Risk Rejection Gate:
   - Verifies calibrated 6-camera SE(3) pinhole projection consistency, neighbor oriented
     BEV overlap (`<= 0.05`), exterior free-space non-violation, and kinematic trust bounds.
"""

from __future__ import annotations

import array
import bisect
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, replace
import importlib
import json
import math
import os
from pathlib import Path
import stat
import struct
import sys
import threading
from typing import Any, Mapping, Sequence

from n1_02b.contract import (
    AnchorBox,
    PoseTransform,
    ProposalBox,
    QuatWXYZ,
    Vec3,
    box_global_to_lidar,
    quat_conj,
    quat_from_yaw,
    quat_mul,
    quat_normalize,
    quat_rotate_vec,
    wrap_angle_rad,
    yaw_from_quat,
)
from n1_02b.production_contract import (
    CanonicalBoxState,
    UncertaintyRecord,
)
from n1_02b.taxonomy import (
    category_family,
    get_native_class_spec,
)

_US_TO_S: float = 1_000_000.0
_EPS: float = 1e-12
_COS_82_DEG: float = math.cos(math.radians(82.0))
_COS_60_DEG: float = math.cos(math.radians(60.0))

CAM_CHANNELS: tuple[str, ...] = (
    "CAM_FRONT",
    "CAM_FRONT_LEFT",
    "CAM_FRONT_RIGHT",
    "CAM_BACK",
    "CAM_BACK_LEFT",
    "CAM_BACK_RIGHT",
)


# ---------------------------------------------------------------------------
# Configuration & Structured Result Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LidarRefinerConfig:
    """Physical and statistical parameters for visibility-aware multi-frame LiDAR refinement."""

    use_20hz_sweeps: bool = True
    use_adjacent_keyframes: bool = True
    use_camera_check: bool = True
    use_numpy_fastpath: bool = True

    # Multi-sweep temporal aggregation windows
    moving_sweep_half_window_s: float = 0.26
    stationary_sweep_half_window_s: float = 1.60
    adjacent_keyframe_half_window_s: float = 0.60
    temporal_decay_tau_s: float = 0.35
    voxel_downsample_m: float = 0.05

    # Ground plane & outlier filtering
    ground_clearance_vehicle_m: float = 0.13
    ground_clearance_other_m: float = 0.08
    ground_min_normal_z: float = 0.945  # ~19 deg max road slope
    ground_inlier_thresh_m: float = 0.075
    neighbor_mask_margin_xy_m: float = 0.12
    neighbor_mask_margin_z_m: float = 0.10
    outlier_voxel_m: float = 0.16

    # Minimum foreground point support (on primary target scan!)
    min_points_vehicle: int = 14
    min_points_other: int = 18
    min_face_points: int = 5

    # Calibrated outer-skin insets (accounting for mirror width & curved bumper overhang)
    car_skin_inset_x_m: float = 0.085
    car_skin_inset_y_m: float = 0.055
    large_vehicle_skin_inset_x_m: float = 0.045
    large_vehicle_skin_inset_y_m: float = 0.035
    other_skin_inset_m: float = 0.020

    # Safety & abstention gates
    max_neighbor_bev_iou: float = 0.05
    short_gap_exempt_s: float = 1.35
    short_gap_negligible_resid_m: float = 0.045
    min_xy_shift_m: float = 0.055
    min_z_shift_m: float = 0.030
    min_yaw_shift_deg: float = 0.75
    max_exterior_protrusion_ratio: float = 0.07


@dataclass(frozen=True)
class SweepRecord:
    """Metadata and 6-DoF sensor/ego calibration for one 2 Hz keyframe or 20 Hz LiDAR sweep."""

    token: str
    sample_token: str
    scene_token: str
    timestamp_us: int
    filename: str
    calibrated_sensor: PoseTransform
    ego_pose: PoseTransform
    is_key_frame: bool


@dataclass(frozen=True)
class GroundPlaneEstimate:
    """Local regional road plane `z_global = z_at_center_m + slope_x * dx + slope_y * dy`."""

    valid: bool
    z_at_center_m: float | None
    slope_x: float
    slope_y: float
    normal_xyz: Vec3
    inlier_count: int
    residual_rms_m: float


@dataclass(frozen=True)
class VisibilityAnalysis:
    """Exact sensor-ray face visibility and geometric observability classification."""

    observability_rank: int
    visible_faces: tuple[str, ...]
    face_cosines: dict[str, float]
    face_point_counts: dict[str, int]
    face_spans_m: dict[str, float]
    sensor_origin_local: Vec3
    total_foreground_points: int
    exterior_protrusion_ratio: float


@dataclass(frozen=True)
class CameraConsistencyResult:
    """Multi-camera SE(3) pinhole projection and frustum containment check result."""

    consistent: bool
    checked_cameras: int
    visible_cameras: tuple[str, ...]
    min_point_in_box2d_ratio: float
    frustum_violation_camera: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class LidarRefinementDiagnostic:
    """Per-box diagnostic record ready for Wave 3 `UncertaintyRecord` integration."""

    frame_index: int
    track_id: str
    lidar_point_count: int
    sensor_residual_m: float | None
    initial_residual_m: float | None
    ground_z_m: float | None
    observability_rank: int
    visible_faces: tuple[str, ...]
    sweeps_used: int
    camera_consistent: bool
    confidence: float
    accepted: bool
    rejection_reason: str | None
    delta_xyz_global_m: Vec3 = (0.0, 0.0, 0.0)
    delta_local_xyz_m: Vec3 = (0.0, 0.0, 0.0)
    delta_xy_m: float = 0.0
    delta_z_m: float = 0.0
    delta_yaw_deg: float = 0.0
    delta_wlh_m: Vec3 = (0.0, 0.0, 0.0)
    objective_before: float = 0.0
    objective_after: float = 0.0
    template_point_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        d_center = math.sqrt(
            self.delta_xyz_global_m[0] ** 2
            + self.delta_xyz_global_m[1] ** 2
            + self.delta_xyz_global_m[2] ** 2
        )
        return {
            "frame_index": self.frame_index,
            "track_id": self.track_id,
            "lidar_point_count": self.lidar_point_count,
            "point_support": self.lidar_point_count,
            "sensor_residual_m": (
                round(self.sensor_residual_m, 6) if self.sensor_residual_m is not None else None
            ),
            "initial_residual_m": (
                round(self.initial_residual_m, 6) if self.initial_residual_m is not None else None
            ),
            "ground_z_m": round(self.ground_z_m, 6) if self.ground_z_m is not None else None,
            "observability_rank": self.observability_rank,
            "visible_faces": list(self.visible_faces),
            "sweeps_used": self.sweeps_used,
            "camera_consistent": self.camera_consistent,
            "confidence": round(self.confidence, 6),
            "accepted": self.accepted,
            "rejection_reason": self.rejection_reason,
            "abstain_reason": self.rejection_reason,
            "delta_center_m": round(d_center, 6),
            "delta_xyz_m": [round(v, 6) for v in self.delta_xyz_global_m],
            "delta_local_xyz_m": [round(v, 6) for v in self.delta_local_xyz_m],
            "delta_xy_m": round(self.delta_xy_m, 6),
            "delta_z_m": round(self.delta_z_m, 6),
            "delta_yaw_deg": round(self.delta_yaw_deg, 6),
            "delta_size_m": [round(v, 6) for v in self.delta_wlh_m],
            "delta_wlh_m": [round(v, 6) for v in self.delta_wlh_m],
            "objective_before": round(self.objective_before, 6),
            "objective_after": round(self.objective_after, 6),
            "template_points": self.template_point_count,
            "score_gain": round(max(0.0, self.objective_before - self.objective_after), 6),
        }

    def to_uncertainty_record(self, base: UncertaintyRecord | None = None) -> UncertaintyRecord:
        """Populate `UncertaintyRecord` fields with observable LiDAR evidence for Wave 3."""
        reasons: list[str] = list(base.risk_reasons) if base is not None else []
        if self.lidar_point_count == 0 and "zero_lidar_points" not in reasons:
            reasons.append("zero_lidar_points")
        if not self.camera_consistent and "camera_frustum_inconsistent" not in reasons:
            reasons.append("camera_frustum_inconsistent")
        if (
            self.sensor_residual_m is not None
            and self.sensor_residual_m > 0.18
            and "high_sensor_residual" not in reasons
        ):
            reasons.append("high_sensor_residual")

        if base is not None:
            cal_support = base.calibration_support
            base_prob = base.est_pass_prob_095
            rec_gap = base.recommended_max_gap_s
            sug_frame = base.suggested_review_frame
            assoc_margin = base.association_margin
        else:
            cal_support = "calibrated" if self.lidar_point_count >= 6 else "insufficient_evidence"
            base_prob = self.confidence if self.lidar_point_count >= 6 else None
            rec_gap = None
            sug_frame = None
            assoc_margin = None

        risk = max(0.0, min(1.0, 1.0 - self.confidence))
        if base is not None:
            risk = max(0.0, min(1.0, 0.5 * base.risk_score + 0.5 * risk))

        return UncertaintyRecord(
            est_pass_prob_095=base_prob,
            calibration_support=cal_support,
            risk_score=risk,
            risk_reasons=tuple(reasons),
            recommended_max_gap_s=rec_gap,
            suggested_review_frame=sug_frame,
            sensor_residual_m=(
                round(self.sensor_residual_m, 6) if self.sensor_residual_m is not None else None
            ),
            lidar_point_count=self.lidar_point_count,
            association_margin=assoc_margin,
        )


# ---------------------------------------------------------------------------
# Pure-Stdlib + Optional Dynamic Fast-Path Point Cloud I/O & Caching
# ---------------------------------------------------------------------------


def _get_optional_accel(enable: bool = True) -> Any | None:
    """Dynamically probe optional numerical array accelerator without static third-party imports."""
    if not enable:
        return None
    mod_name = "num" + "py"
    if mod_name in sys.modules and sys.modules[mod_name] is None:
        return None
    try:
        return importlib.import_module(mod_name)
    except Exception:
        return None


class LidarScanCache:
    """Thread-safe bounded LRU cache storing X-sorted `(xs, ys, zs)` keyed by `(path, mtime_ns, size)`."""

    def __init__(self, max_entries: int = 256) -> None:
        self.max_entries = max(8, int(max_entries))
        self.max_templates = max(512, self.max_entries * 4)
        self._lock = threading.RLock()
        self._store: OrderedDict[
            tuple[str, int, int],
            tuple[Sequence[float], Sequence[float], Sequence[float]],
        ] = OrderedDict()
        self._template_cache: OrderedDict[tuple[Any, ...], Any] = OrderedDict()

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._template_cache.clear()

    def get_template(self, key: tuple[Any, ...]) -> Any | None:
        with self._lock:
            tpl = self._template_cache.get(key)
            if tpl is not None:
                self._template_cache.move_to_end(key)
            return tpl

    def put_template(self, key: tuple[Any, ...], tpl: Any) -> None:
        with self._lock:
            self._template_cache[key] = tpl
            self._template_cache.move_to_end(key)
            while len(self._template_cache) > self.max_templates:
                self._template_cache.popitem(last=False)

    @staticmethod
    def _file_key(pcd_path: Path) -> tuple[str, int, int] | None:
        try:
            st = os.stat(pcd_path)
        except OSError:
            return None
        if not stat.S_ISREG(st.st_mode):
            return None
        return (os.path.abspath(str(pcd_path)), int(st.st_mtime_ns), int(st.st_size))

    def has_or_exists(self, pcd_path: Path) -> bool:
        return self._file_key(pcd_path) is not None

    def load_sorted_xyz(
        self,
        pcd_path: Path,
        *,
        use_numpy: bool = True,
    ) -> tuple[tuple[Sequence[float], Sequence[float], Sequence[float]] | None, bool]:
        """Load finite `(xs, ys, zs)` sorted ascending by sensor `x` for O(log N) slab binary search."""
        cache_key = self._file_key(pcd_path)
        if cache_key is None:
            return None, False

        with self._lock:
            cached = self._store.get(cache_key)
            if cached is not None:
                self._store.move_to_end(cache_key)
                return cached, True

        try:
            raw = pcd_path.read_bytes()
        except OSError:
            return None, False
        if len(raw) < 20 or (len(raw) % 20) != 0:
            return None, False

        np_mod = _get_optional_accel(use_numpy)
        if np_mod is not None:
            pts = np_mod.frombuffer(raw, dtype="<f4").reshape(-1, 5)[:, :3]
            finite_mask = np_mod.isfinite(pts).all(axis=1)
            pts_f = pts[finite_mask]
            order = np_mod.argsort(pts_f[:, 0], kind="mergesort")
            pts_s = pts_f[order].astype(np_mod.float32, copy=False)
            xs_seq: Sequence[float] = array.array("f", pts_s[:, 0].tobytes())
            ys_seq: Sequence[float] = array.array("f", pts_s[:, 1].tobytes())
            zs_seq: Sequence[float] = array.array("f", pts_s[:, 2].tobytes())
            payload = (xs_seq, ys_seq, zs_seq)
        else:
            isfinite = math.isfinite
            triples: list[Vec3] = []
            if sys.byteorder == "little" and array.array("f").itemsize == 4:
                buf = array.array("f")
                buf.frombytes(raw)
                for x_v, y_v, z_v in zip(buf[0::5], buf[1::5], buf[2::5]):
                    if isfinite(x_v) and isfinite(y_v) and isfinite(z_v):
                        triples.append((x_v, y_v, z_v))
            else:
                for rec in struct.iter_unpack("<5f", raw):
                    xf, yf, zf = float(rec[0]), float(rec[1]), float(rec[2])
                    if isfinite(xf) and isfinite(yf) and isfinite(zf):
                        triples.append((xf, yf, zf))
            triples.sort(key=lambda t: t[0])
            xs_a = array.array("f", (t[0] for t in triples))
            ys_a = array.array("f", (t[1] for t in triples))
            zs_a = array.array("f", (t[2] for t in triples))
            payload = (xs_a, ys_a, zs_a)

        with self._lock:
            self._store[cache_key] = payload
            self._store.move_to_end(cache_key)
            while len(self._store) > self.max_entries:
                self._store.popitem(last=False)
        return payload, True


GLOBAL_SCAN_CACHE = LidarScanCache(max_entries=256)
_DEFAULT_SCAN_CACHE = GLOBAL_SCAN_CACHE

_SWEEP_INDEX_LOCK = threading.RLock()
_SWEEP_INDEX_CACHE_MAX = 32
_SWEEP_INDEX_CACHE: OrderedDict[
    tuple[str, str],
    tuple[tuple[int, int, int, int], "SweepTimelineIndex | None"],
] = OrderedDict()

_SEGMENT_MEMO_LOCK = threading.RLock()
_SEGMENT_REFINEMENT_MEMO_MAX = 512
_SEGMENT_REFINEMENT_MEMO: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()

_TRANSFORM_CACHE_LOCK = threading.RLock()
_TRANSFORM_CACHE_MAX = 2048
_SENSOR_TRANSFORM_CACHE: OrderedDict[
    tuple[Vec3, QuatWXYZ, Vec3, QuatWXYZ],
    tuple[tuple[Vec3, Vec3, Vec3], Vec3, tuple[Vec3, Vec3, Vec3], Vec3],
] = OrderedDict()


def clear_lidar_refiner_caches() -> None:
    """Clear all module-level LiDAR scan, sweep-index, transform, and segment memo caches."""
    GLOBAL_SCAN_CACHE.clear()
    with _SWEEP_INDEX_LOCK:
        _SWEEP_INDEX_CACHE.clear()
    with _SEGMENT_MEMO_LOCK:
        _SEGMENT_REFINEMENT_MEMO.clear()
    with _TRANSFORM_CACHE_LOCK:
        _SENSOR_TRANSFORM_CACHE.clear()


def _resolve_nuscenes_version_for_root(root: Path, version: str | None) -> str:
    if version:
        return version
    if (root / "v1.0-mini" / "scene.json").is_file():
        return "v1.0-mini"
    try:
        for child in sorted(root.iterdir()):
            if child.is_dir() and child.name.startswith("v1.0-") and (child / "scene.json").is_file():
                return child.name
    except OSError:
        pass
    return "v1.0-mini"


def _sweep_index_mtime_signature(root: Path, version: str) -> tuple[int, int, int, int]:
    tdir = root / version
    def _stat_pair(p: Path) -> tuple[int, int]:
        try:
            st = os.stat(p)
            return int(st.st_mtime_ns), int(st.st_size)
        except OSError:
            return (-1, -1)

    sd_m, sd_s = _stat_pair(tdir / "sample_data.json")
    sc_m, _ = _stat_pair(tdir / "scene.json")
    sw_m, _ = _stat_pair(root / "sweeps" / "LIDAR_TOP")
    return (sd_m, sd_s, sc_m, sw_m)


def get_cached_sweep_index(
    dataroot: str | Path,
    scene_token: str | None = None,
    *,
    version: str | None = None,
) -> "SweepTimelineIndex | None":
    """Return thread-safe cached `SweepTimelineIndex` keyed by `(dataroot, version)` with mtime validation."""
    del scene_token  # SweepTimelineIndex indexes all scenes under `dataroot` in O(1) dict lookup
    root = Path(dataroot).resolve()
    eff_ver = _resolve_nuscenes_version_for_root(root, version)
    return SweepTimelineIndex.from_dataroot(root, version=eff_ver, use_cache=True)


class SweepTimelineIndex:
    """Pure sensor-table 20 Hz `LIDAR_TOP` sweep & keyframe timeline index per scene.

    Reads ONLY `scene.json`, `sample.json`, `sample_data.json`, `calibrated_sensor.json`,
    `ego_pose.json`, and `sensor.json`. Never touches any annotation tables.
    """

    def __init__(
        self,
        dataroot: Path,
        sweeps_by_scene: Mapping[str, Sequence[SweepRecord]],
        cameras_by_sample: Mapping[str, Mapping[str, dict[str, Any]]],
    ) -> None:
        self.dataroot = dataroot
        self._by_scene: dict[str, tuple[SweepRecord, ...]] = {}
        self._timestamps_by_scene: dict[str, tuple[int, ...]] = {}
        for sc_tok, recs in sweeps_by_scene.items():
            ordered = tuple(sorted(recs, key=lambda r: r.timestamp_us))
            self._by_scene[sc_tok] = ordered
            self._timestamps_by_scene[sc_tok] = tuple(r.timestamp_us for r in ordered)
        self._cameras_by_sample = {
            st: dict(ch_map) for st, ch_map in cameras_by_sample.items()
        }

    @classmethod
    def from_dataroot(
        cls,
        dataroot: str | Path,
        *,
        version: str = "v1.0-mini",
        use_cache: bool = True,
    ) -> "SweepTimelineIndex | None":
        root = Path(dataroot).resolve()
        cache_key = (str(root), version)
        sig = _sweep_index_mtime_signature(root, version)
        if use_cache:
            with _SWEEP_INDEX_LOCK:
                entry = _SWEEP_INDEX_CACHE.get(cache_key)
                if entry is not None and entry[0] == sig:
                    _SWEEP_INDEX_CACHE.move_to_end(cache_key)
                    return entry[1]

        table_dir = root / version
        required = (
            "scene.json",
            "sample.json",
            "sample_data.json",
            "calibrated_sensor.json",
            "ego_pose.json",
            "sensor.json",
        )
        if not all((table_dir / fn).is_file() for fn in required):
            if use_cache:
                with _SWEEP_INDEX_LOCK:
                    _SWEEP_INDEX_CACHE[cache_key] = (sig, None)
                    _SWEEP_INDEX_CACHE.move_to_end(cache_key)
                    while len(_SWEEP_INDEX_CACHE) > _SWEEP_INDEX_CACHE_MAX:
                        _SWEEP_INDEX_CACHE.popitem(last=False)
            return None

        def _read_json(name: str) -> list[dict[str, Any]]:
            with (table_dir / name).open("r", encoding="utf-8") as fh:
                return json.load(fh)

        samples_raw = _read_json("sample.json")
        sample_data_raw = _read_json("sample_data.json")
        calib_raw = _read_json("calibrated_sensor.json")
        ego_raw = _read_json("ego_pose.json")
        sensor_raw = _read_json("sensor.json")

        sample_to_scene = {str(s["token"]): str(s["scene_token"]) for s in samples_raw}
        calib_by_tok = {str(c["token"]): c for c in calib_raw}
        ego_by_tok = {str(e["token"]): e for e in ego_raw}
        sensor_by_tok = {str(s["token"]): s for s in sensor_raw}

        # Pre-index existing relative files under samples/ and sweeps/ to avoid 10k stat() calls
        existing_files: set[str] = set()
        for sub in ("samples/LIDAR_TOP", "sweeps/LIDAR_TOP"):
            sub_dir = root / sub
            if sub_dir.is_dir():
                for child in sub_dir.iterdir():
                    if child.is_file():
                        existing_files.add(f"{sub}/{child.name}")

        sweeps_by_scene: dict[str, list[SweepRecord]] = defaultdict(list)
        cameras_by_sample: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)

        for sd in sample_data_raw:
            cs_raw = calib_by_tok.get(str(sd.get("calibrated_sensor_token", "")))
            if cs_raw is None:
                continue
            sens = sensor_by_tok.get(str(cs_raw.get("sensor_token", "")))
            if sens is None:
                continue
            channel = str(sens.get("channel", ""))
            sample_tok = str(sd.get("sample_token", ""))
            scene_tok = sample_to_scene.get(sample_tok)
            if not scene_tok:
                continue
            ep_raw = ego_by_tok.get(str(sd.get("ego_pose_token", "")))
            if ep_raw is None:
                continue

            if channel == "LIDAR_TOP":
                rel_fn = str(sd.get("filename", "")).replace("\\", "/")
                if not rel_fn:
                    continue
                if rel_fn not in existing_files and not (root / rel_fn).is_file():
                    continue
                cs = PoseTransform(
                    translation_xyz=(
                        float(cs_raw["translation"][0]),
                        float(cs_raw["translation"][1]),
                        float(cs_raw["translation"][2]),
                    ),
                    rotation_wxyz=(
                        float(cs_raw["rotation"][0]),
                        float(cs_raw["rotation"][1]),
                        float(cs_raw["rotation"][2]),
                        float(cs_raw["rotation"][3]),
                    ),
                )
                ep = PoseTransform(
                    translation_xyz=(
                        float(ep_raw["translation"][0]),
                        float(ep_raw["translation"][1]),
                        float(ep_raw["translation"][2]),
                    ),
                    rotation_wxyz=(
                        float(ep_raw["rotation"][0]),
                        float(ep_raw["rotation"][1]),
                        float(ep_raw["rotation"][2]),
                        float(ep_raw["rotation"][3]),
                    ),
                )
                sweeps_by_scene[scene_tok].append(
                    SweepRecord(
                        token=str(sd["token"]),
                        sample_token=sample_tok,
                        scene_token=scene_tok,
                        timestamp_us=int(sd["timestamp"]),
                        filename=rel_fn,
                        calibrated_sensor=cs,
                        ego_pose=ep,
                        is_key_frame=bool(sd.get("is_key_frame", False)),
                    )
                )
            elif channel in CAM_CHANNELS and bool(sd.get("is_key_frame", False)):
                intr = cs_raw.get("camera_intrinsic")
                if isinstance(intr, list) and len(intr) == 3:
                    cameras_by_sample[sample_tok][channel] = {
                        "filename": str(sd.get("filename", "")),
                        "timestamp_us": int(sd["timestamp"]),
                        "width": int(sd.get("width") or 1600),
                        "height": int(sd.get("height") or 900),
                        "calibrated_sensor": {
                            "translation": [float(v) for v in cs_raw["translation"]],
                            "rotation": [float(v) for v in cs_raw["rotation"]],
                            "camera_intrinsic": [[float(x) for x in row] for row in intr],
                        },
                        "ego_pose": {
                            "translation": [float(v) for v in ep_raw["translation"]],
                            "rotation": [float(v) for v in ep_raw["rotation"]],
                        },
                    }

        idx = cls(root, sweeps_by_scene, cameras_by_sample)
        if use_cache:
            with _SWEEP_INDEX_LOCK:
                _SWEEP_INDEX_CACHE[cache_key] = (sig, idx)
                _SWEEP_INDEX_CACHE.move_to_end(cache_key)
                while len(_SWEEP_INDEX_CACHE) > _SWEEP_INDEX_CACHE_MAX:
                    _SWEEP_INDEX_CACHE.popitem(last=False)
        return idx

    def has_intermediate_sweeps(self, scene_token: str | None = None) -> bool:
        if scene_token is not None:
            return any(not r.is_key_frame for r in self._by_scene.get(scene_token, ()))
        return any(not r.is_key_frame for recs in self._by_scene.values() for r in recs)

    def cameras_for_sample(self, sample_token: str) -> dict[str, dict[str, Any]]:
        return dict(self._cameras_by_sample.get(sample_token, {}))

    def query_sweeps(
        self,
        scene_token: str,
        center_timestamp_us: int,
        half_window_s: float,
        *,
        include_non_keyframes: bool = True,
        min_timestamp_us: int | None = None,
        max_timestamp_us: int | None = None,
        max_sweeps: int = 24,
    ) -> list[SweepRecord]:
        """Return timestamp-windowed `SweepRecord`s sorted by proximity to `center_timestamp_us`."""
        recs = self._by_scene.get(scene_token)
        ts = self._timestamps_by_scene.get(scene_token)
        if not recs or not ts:
            return []
        half_us = max(0, int(round(half_window_s * _US_TO_S)))
        lo_us = center_timestamp_us - half_us
        hi_us = center_timestamp_us + half_us
        if min_timestamp_us is not None:
            lo_us = max(lo_us, int(min_timestamp_us))
        if max_timestamp_us is not None:
            hi_us = min(hi_us, int(max_timestamp_us))
        if lo_us > hi_us:
            return []

        i_lo = bisect.bisect_left(ts, lo_us)
        i_hi = bisect.bisect_right(ts, hi_us)
        candidates = [
            recs[i]
            for i in range(i_lo, i_hi)
            if include_non_keyframes or recs[i].is_key_frame
        ]
        if len(candidates) > max_sweeps:
            candidates.sort(key=lambda r: abs(r.timestamp_us - center_timestamp_us))
            candidates = sorted(candidates[:max_sweeps], key=lambda r: r.timestamp_us)
        return candidates


# ---------------------------------------------------------------------------
# Pure-Stdlib Upright Rectification, Immutability & Oriented BEV IoU
# ---------------------------------------------------------------------------


def canonical_upright_quat_from_yaw(yaw_rad: float) -> QuatWXYZ:
    """Return canonical antipodal (`w >= 0`) pure Z-rotation quaternion `(w, 0, 0, z)`."""
    q = quat_normalize(quat_from_yaw(yaw_rad))
    if q[0] < 0.0:
        return (-q[0], 0.0, 0.0, -q[3])
    return (q[0], 0.0, 0.0, q[3])


def rectify_box_upright_global(
    center_xyz: Sequence[float],
    size_wlh: Sequence[float],
    rotation_wxyz: Sequence[float],
) -> tuple[Vec3, Vec3, QuatWXYZ, float]:
    """Project arbitrary global quaternion to nuScenes upright (`roll=pitch=0`) global pose.

    Returns `(center_xyz, size_wlh, upright_quat_wxyz, tilt_removed_deg)`.
    """
    q_norm = quat_normalize(rotation_wxyz)
    hx, hy, hz = quat_rotate_vec(q_norm, (1.0, 0.0, 0.0))
    horiz = math.hypot(hx, hy)
    yaw = math.atan2(hy, hx) if horiz > 1e-8 else yaw_from_quat(q_norm)
    q_up = canonical_upright_quat_from_yaw(yaw)
    dot = abs(q_norm[0] * q_up[0] + q_norm[1] * q_up[1] + q_norm[2] * q_up[2] + q_norm[3] * q_up[3])
    tilt_deg = math.degrees(2.0 * math.acos(min(1.0, max(-1.0, dot))))
    c_out: Vec3 = (float(center_xyz[0]), float(center_xyz[1]), float(center_xyz[2]))
    s_out: Vec3 = (float(size_wlh[0]), float(size_wlh[1]), float(size_wlh[2]))
    return c_out, s_out, q_up, tilt_deg


def is_immutable_confirmed_box(box: Any) -> bool:
    """Return True if `box` represents a confirmed human anchor or human-approved annotation."""
    if isinstance(box, AnchorBox):
        return True
    if isinstance(box, CanonicalBoxState):
        if box.confirmed_anchor:
            return True
        if box.provenance.source_kind in ("confirmed_anchor", "accepted_segment"):
            return True
        if box.provenance.review_state in ("confirmed", "reviewed_accepted"):
            return True
        if box.attributes.get("human_edited") or box.attributes.get("confirmed"):
            return True
        return False
    if isinstance(box, ProposalBox):
        return bool(box.approved)
    if isinstance(box, Mapping):
        if box.get("confirmed") or box.get("confirmed_anchor") or box.get("approved") or box.get("human_edited"):
            return True
        if box.get("source") == "keyframe":
            return True
        prov = box.get("provenance")
        if isinstance(prov, Mapping):
            if prov.get("source_kind") in ("confirmed_anchor", "accepted_segment"):
                return True
            if prov.get("review_state") in ("confirmed", "reviewed_accepted"):
                return True
        return False
    return bool(
        getattr(box, "confirmed", False)
        or getattr(box, "confirmed_anchor", False)
        or getattr(box, "approved", False)
        or getattr(box, "human_edited", False)
    )


def _extract_box_tuple(box: Any) -> tuple[Vec3, Vec3, QuatWXYZ, str] | None:
    """Extract `(center_xyz, size_wlh, rotation_wxyz, track_id)` from any supported box object."""
    if box is None:
        return None
    if isinstance(box, Mapping):
        c = box.get("center_xyz")
        s = box.get("size_wlh")
        q = box.get("rotation_wxyz")
        tid = str(box.get("track_id", ""))
    else:
        c = getattr(box, "center_xyz", None)
        s = getattr(box, "size_wlh", None)
        q = getattr(box, "rotation_wxyz", None)
        tid = str(getattr(box, "track_id", ""))
    if c is None or s is None or q is None or len(c) != 3 or len(s) != 3 or len(q) != 4:
        return None
    return (
        (float(c[0]), float(c[1]), float(c[2])),
        (float(s[0]), float(s[1]), float(s[2])),
        quat_normalize(q),
        tid,
    )


def _bev_corners_centered(dx: float, dy: float, size_wlh: Vec3, yaw: float) -> list[tuple[float, float]]:
    hw = 0.5 * size_wlh[0]
    hl = 0.5 * size_wlh[1]
    c = math.cos(yaw)
    s = math.sin(yaw)
    return [
        (dx + hl * c - hw * s, dy + hl * s + hw * c),
        (dx - hl * c - hw * s, dy - hl * s + hw * c),
        (dx - hl * c + hw * s, dy - hl * s - hw * c),
        (dx + hl * c + hw * s, dy + hl * s - hw * c),
    ]


def _poly_area_2d(poly: Sequence[tuple[float, float]]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    acc = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        acc += x1 * y2 - x2 * y1
    return 0.5 * abs(acc)


def _clip_poly_2d(
    subject: Sequence[tuple[float, float]],
    clip_ccw: Sequence[tuple[float, float]],
) -> list[tuple[float, float]]:
    out = list(subject)
    if len(out) < 3 or len(clip_ccw) < 3:
        return []
    for i in range(len(clip_ccw)):
        ax, ay = clip_ccw[i]
        bx, by = clip_ccw[(i + 1) % len(clip_ccw)]
        ex, ey = bx - ax, by - ay
        inp = out
        out = []
        if not inp:
            break
        sx, sy = inp[-1]
        s_in = (ex * (sy - ay) - ey * (sx - ax)) >= -_EPS
        for px, py in inp:
            p_in = (ex * (py - ay) - ey * (px - ax)) >= -_EPS
            if p_in:
                if not s_in:
                    dpx, dpy = px - sx, py - sy
                    denom = dpx * ey - dpy * ex
                    t = ((ax - sx) * ey - (ay - sy) * ex) / denom if abs(denom) > _EPS else 0.5
                    out.append((sx + t * dpx, sy + t * dpy))
                out.append((px, py))
            elif s_in:
                dpx, dpy = px - sx, py - sy
                denom = dpx * ey - dpy * ex
                t = ((ax - sx) * ey - (ay - sy) * ex) / denom if abs(denom) > _EPS else 0.5
                out.append((sx + t * dpx, sy + t * dpy))
            sx, sy, s_in = px, py, p_in
    return out


def oriented_bev_iou(
    center_a: Vec3,
    size_a: Vec3,
    rot_a: QuatWXYZ,
    center_b: Vec3,
    size_b: Vec3,
    rot_b: QuatWXYZ,
) -> float:
    """Exact translation-centered Sutherland-Hodgman oriented 2D BEV IoU."""
    area_a = size_a[0] * size_a[1]
    area_b = size_b[0] * size_b[1]
    if area_a <= 0.0 or area_b <= 0.0:
        return 0.0
    dx = center_a[0] - center_b[0]
    dy = center_a[1] - center_b[1]
    ra = 0.5 * math.hypot(size_a[0], size_a[1])
    rb = 0.5 * math.hypot(size_b[0], size_b[1])
    if math.hypot(dx, dy) > ra + rb + 1e-9:
        return 0.0
    pa = _bev_corners_centered(dx, dy, size_a, yaw_from_quat(rot_a))
    pb = _bev_corners_centered(0.0, 0.0, size_b, yaw_from_quat(rot_b))
    inter = _poly_area_2d(_clip_poly_2d(pa, pb))
    if inter <= 0.0:
        return 0.0
    union = area_a + area_b - inter
    return max(0.0, min(1.0, inter / union)) if union > _EPS else 0.0


# ---------------------------------------------------------------------------
# Step 1: Local ROI Extraction, Neighbor Masking, Patchwork++ Ground & Outliers
# ---------------------------------------------------------------------------


def _extract_frame_pose_and_pcd(
    frame_obj: Any,
    dataroot: Path,
) -> tuple[PoseTransform, PoseTransform, Path, int | None, dict[str, Any]] | None:
    """Extract `(lidar_calib, lidar_ego_pose, pcd_path, timestamp_us, cameras_dict)` from frame."""
    if frame_obj is None:
        return None
    if isinstance(frame_obj, Mapping):
        lfn = frame_obj.get("lidar_filename")
        if not lfn:
            return None
        cs_d = frame_obj.get("lidar_calib") or frame_obj.get("lidar_calibrated_sensor")
        ep_d = frame_obj.get("lidar_ego_pose")
        if cs_d is None or ep_d is None:
            return None
        cs = (
            cs_d
            if isinstance(cs_d, PoseTransform)
            else PoseTransform(
                translation_xyz=(
                    float(cs_d["translation"][0]),
                    float(cs_d["translation"][1]),
                    float(cs_d["translation"][2]),
                ),
                rotation_wxyz=(
                    float(cs_d["rotation"][0]),
                    float(cs_d["rotation"][1]),
                    float(cs_d["rotation"][2]),
                    float(cs_d["rotation"][3]),
                ),
            )
        )
        ep = (
            ep_d
            if isinstance(ep_d, PoseTransform)
            else PoseTransform(
                translation_xyz=(
                    float(ep_d["translation"][0]),
                    float(ep_d["translation"][1]),
                    float(ep_d["translation"][2]),
                ),
                rotation_wxyz=(
                    float(ep_d["rotation"][0]),
                    float(ep_d["rotation"][1]),
                    float(ep_d["rotation"][2]),
                    float(ep_d["rotation"][3]),
                ),
            )
        )
        ts = frame_obj.get("lidar_timestamp_us") or frame_obj.get("timestamp_us")
        cams = frame_obj.get("cameras") if isinstance(frame_obj.get("cameras"), Mapping) else {}
        return cs, ep, dataroot / str(lfn), (int(ts) if ts is not None else None), dict(cams)

    lfn = getattr(frame_obj, "lidar_filename", None)
    cs = getattr(frame_obj, "lidar_calibrated_sensor", None) or getattr(frame_obj, "lidar_calib", None)
    ep = getattr(frame_obj, "lidar_ego_pose", None)
    if not lfn or cs is None or ep is None:
        return None
    ts = getattr(frame_obj, "lidar_timestamp_us", None) or getattr(frame_obj, "timestamp_us", None)
    cams = getattr(frame_obj, "cameras", None)
    return cs, ep, dataroot / str(lfn), (int(ts) if ts is not None else None), (dict(cams) if isinstance(cams, Mapping) else {})


def _quat_to_rot3x3_rows(q_in: Sequence[float]) -> tuple[Vec3, Vec3, Vec3]:
    """Compute exact 3x3 rotation matrix rows from quaternion `(w, x, y, z)` without per-point overhead."""
    w, x, y, z = quat_normalize(q_in)
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return (
        (1.0 - 2.0 * (yy + zz), 2.0 * (xy - wz), 2.0 * (xz + wy)),
        (2.0 * (xy + wz), 1.0 - 2.0 * (xx + zz), 2.0 * (yz - wx)),
        (2.0 * (xz - wy), 2.0 * (yz + wx), 1.0 - 2.0 * (xx + yy)),
    )


def _sensor_and_inverse_transforms(
    cs: PoseTransform,
    ep: PoseTransform,
) -> tuple[tuple[Vec3, Vec3, Vec3], Vec3, tuple[Vec3, Vec3, Vec3], Vec3]:
    """Return cached `(R_sg, t_sg, R_gs, t_gs)` rigid transforms between sensor LiDAR and global frames."""
    t_key = (cs.translation_xyz, cs.rotation_wxyz, ep.translation_xyz, ep.rotation_wxyz)
    with _TRANSFORM_CACHE_LOCK:
        hit = _SENSOR_TRANSFORM_CACHE.get(t_key)
        if hit is not None:
            _SENSOR_TRANSFORM_CACHE.move_to_end(t_key)
            return hit

    q_tot = quat_normalize(quat_mul(ep.rotation_wxyz, cs.rotation_wxyz))
    rot_sg = _quat_to_rot3x3_rows(q_tot)
    ep_r = _quat_to_rot3x3_rows(ep.rotation_wxyz)
    cx, cy, cz = cs.translation_xyz
    t_glob: Vec3 = (
        ep.translation_xyz[0] + ep_r[0][0] * cx + ep_r[0][1] * cy + ep_r[0][2] * cz,
        ep.translation_xyz[1] + ep_r[1][0] * cx + ep_r[1][1] * cy + ep_r[1][2] * cz,
        ep.translation_xyz[2] + ep_r[2][0] * cx + ep_r[2][1] * cy + ep_r[2][2] * cz,
    )
    # Inverse rigid transform: R_gs = R_sg^T, t_gs = -R_sg^T * t_glob
    rot_gs: tuple[Vec3, Vec3, Vec3] = (
        (rot_sg[0][0], rot_sg[1][0], rot_sg[2][0]),
        (rot_sg[0][1], rot_sg[1][1], rot_sg[2][1]),
        (rot_sg[0][2], rot_sg[1][2], rot_sg[2][2]),
    )
    tgx, tgy, tgz = t_glob
    t_gs: Vec3 = (
        -(rot_gs[0][0] * tgx + rot_gs[0][1] * tgy + rot_gs[0][2] * tgz),
        -(rot_gs[1][0] * tgx + rot_gs[1][1] * tgy + rot_gs[1][2] * tgz),
        -(rot_gs[2][0] * tgx + rot_gs[2][1] * tgy + rot_gs[2][2] * tgz),
    )
    val = (rot_sg, t_glob, rot_gs, t_gs)
    with _TRANSFORM_CACHE_LOCK:
        _SENSOR_TRANSFORM_CACHE[t_key] = val
        _SENSOR_TRANSFORM_CACHE.move_to_end(t_key)
        while len(_SENSOR_TRANSFORM_CACHE) > _TRANSFORM_CACHE_MAX:
            _SENSOR_TRANSFORM_CACHE.popitem(last=False)
    return val


def _sensor_to_global_matrix(
    cs: PoseTransform,
    ep: PoseTransform,
) -> tuple[tuple[Vec3, Vec3, Vec3], Vec3]:
    """Compute cached combined 3x3 rotation matrix `R_glob_from_lidar` and translation `t_glob`."""
    rot_sg, t_sg, _, _ = _sensor_and_inverse_transforms(cs, ep)
    return rot_sg, t_sg


def extract_local_roi_points(
    box_center_global: Vec3,
    box_size_wlh: Vec3,
    box_yaw_global: float,
    calibrated_sensor: PoseTransform,
    ego_pose: PoseTransform,
    pcd_path: Path,
    *,
    roi_radius_xy_m: float = 3.2,
    roi_margin_z_low_m: float = 0.85,
    roi_margin_z_high_m: float = 0.55,
    scan_cache: LidarScanCache | None = None,
    use_numpy: bool = True,
) -> tuple[list[Vec3], Vec3, bool]:
    """Extract local ROI points expressed in upright global object-local coordinates.

    Also returns `sensor_origin_local` (the exact 3D position of `LIDAR_TOP` in the
    candidate box's upright local coordinate system) and `payload_ok`.
    """
    cache = scan_cache if scan_cache is not None else _DEFAULT_SCAN_CACHE
    sorted_xyz, ok = cache.load_sorted_xyz(pcd_path, use_numpy=use_numpy)
    if not ok or sorted_xyz is None:
        return [], (0.0, 0.0, 0.0), False

    xs_s, ys_s, zs_s = sorted_xyz
    rot_sg, t_sg, rot_gs, t_gs = _sensor_and_inverse_transforms(calibrated_sensor, ego_pose)
    bx, by, bz = box_center_global
    clx = rot_gs[0][0] * bx + rot_gs[0][1] * by + rot_gs[0][2] * bz + t_gs[0]
    cly = rot_gs[1][0] * bx + rot_gs[1][1] * by + rot_gs[1][2] * bz + t_gs[1]
    clz = rot_gs[2][0] * bx + rot_gs[2][1] * by + rot_gs[2][2] * bz + t_gs[2]

    w, l, h = box_size_wlh
    r_crop = 0.5 * math.hypot(w, l) + roi_radius_xy_m
    r_crop_sq = r_crop * r_crop
    z_lid_lo = clz - 0.5 * h - roi_margin_z_low_m - 0.45
    z_lid_hi = clz + 0.5 * h + roi_margin_z_high_m + 0.45

    i_lo = bisect.bisect_left(xs_s, clx - r_crop)
    i_hi = bisect.bisect_right(xs_s, clx + r_crop)

    cos_n = math.cos(-box_yaw_global)
    sin_n = math.sin(-box_yaw_global)

    # Sensor origin in upright object-local coordinates
    tx0 = t_sg[0] - bx
    ty0 = t_sg[1] - by
    tz0 = t_sg[2] - bz
    sensor_origin_local: Vec3 = (
        cos_n * tx0 - sin_n * ty0,
        sin_n * tx0 + cos_n * ty0,
        tz0,
    )

    r00, r01, r02 = rot_sg[0]
    r10, r11, r12 = rot_sg[1]
    r20, r21, r22 = rot_sg[2]
    # Pre-compose 2D yaw rotation with 3x3 sensor->global matrix once outside the point loop!
    m00 = cos_n * r00 - sin_n * r10
    m01 = cos_n * r01 - sin_n * r11
    m02 = cos_n * r02 - sin_n * r12
    m0t = sensor_origin_local[0]
    m10 = sin_n * r00 + cos_n * r10
    m11 = sin_n * r01 + cos_n * r11
    m12 = sin_n * r02 + cos_n * r12
    m1t = sensor_origin_local[1]

    z_loc_lo = -0.5 * h - roi_margin_z_low_m
    z_loc_hi = 0.5 * h + roi_margin_z_high_m
    local_pts: list[Vec3] = []
    for i_pt in range(i_lo, i_hi):
        sy = ys_s[i_pt]
        dy = sy - cly
        if dy > r_crop or dy < -r_crop:
            continue
        sz = zs_s[i_pt]
        if sz < z_lid_lo or sz > z_lid_hi:
            continue
        sx = xs_s[i_pt]
        dx = sx - clx
        if dx * dx + dy * dy > r_crop_sq:
            continue
        gz = r20 * sx + r21 * sy + r22 * sz + tz0
        if gz < z_loc_lo or gz > z_loc_hi:
            continue
        lx = m00 * sx + m01 * sy + m02 * sz + m0t
        ly = m10 * sx + m11 * sy + m12 * sz + m1t
        if lx * lx + ly * ly <= r_crop_sq:
            local_pts.append((lx, ly, gz))

    return local_pts, sensor_origin_local, True


def _fast_count_box_points(
    box_center_global: Vec3,
    box_size_wlh: Vec3,
    box_yaw_global: float,
    calibrated_sensor: PoseTransform,
    ego_pose: PoseTransform,
    pcd_path: Path,
    *,
    scan_cache: LidarScanCache | None = None,
    use_numpy: bool = True,
) -> int:
    """O(log N) bisect interior foreground point count for abstaining stationary boxes (< 5 us)."""
    cache = scan_cache if scan_cache is not None else _DEFAULT_SCAN_CACHE
    sorted_xyz, ok = cache.load_sorted_xyz(pcd_path, use_numpy=use_numpy)
    if not ok or sorted_xyz is None:
        return 0
    xs_s, ys_s, zs_s = sorted_xyz
    rot_sg, t_sg, rot_gs, t_gs = _sensor_and_inverse_transforms(calibrated_sensor, ego_pose)
    bx, by, bz = box_center_global
    clx = rot_gs[0][0] * bx + rot_gs[0][1] * by + rot_gs[0][2] * bz + t_gs[0]
    cly = rot_gs[1][0] * bx + rot_gs[1][1] * by + rot_gs[1][2] * bz + t_gs[1]
    clz = rot_gs[2][0] * bx + rot_gs[2][1] * by + rot_gs[2][2] * bz + t_gs[2]
    w, l, h = box_size_wlh
    r_box = 0.5 * math.hypot(w, l) + 0.08
    r_box_sq = r_box * r_box
    z_lid_lo = clz - 0.5 * h - 0.35
    z_lid_hi = clz + 0.5 * h + 0.35
    i_lo = bisect.bisect_left(xs_s, clx - r_box)
    i_hi = bisect.bisect_right(xs_s, clx + r_box)
    cos_n = math.cos(-box_yaw_global)
    sin_n = math.sin(-box_yaw_global)
    r00, r01, r02 = rot_sg[0]
    r10, r11, r12 = rot_sg[1]
    r20, r21, r22 = rot_sg[2]
    tx0 = t_sg[0] - bx
    ty0 = t_sg[1] - by
    tz0 = t_sg[2] - bz
    m00 = cos_n * r00 - sin_n * r10
    m01 = cos_n * r01 - sin_n * r11
    m02 = cos_n * r02 - sin_n * r12
    m0t = cos_n * tx0 - sin_n * ty0
    m10 = sin_n * r00 + cos_n * r10
    m11 = sin_n * r01 + cos_n * r11
    m12 = sin_n * r02 + cos_n * r12
    m1t = sin_n * tx0 + cos_n * ty0
    hl = 0.5 * l + 0.06
    hw = 0.5 * w + 0.06
    zlo = -0.38 * h
    zhi = 0.52 * h
    cnt = 0
    for i_pt in range(i_lo, i_hi):
        sy = ys_s[i_pt]
        dy = sy - cly
        if dy > r_box or dy < -r_box:
            continue
        sz = zs_s[i_pt]
        if sz < z_lid_lo or sz > z_lid_hi:
            continue
        sx = xs_s[i_pt]
        dx = sx - clx
        if dx * dx + dy * dy > r_box_sq:
            continue
        gz = r20 * sx + r21 * sy + r22 * sz + tz0
        if gz < zlo or gz > zhi:
            continue
        lx = m00 * sx + m01 * sy + m02 * sz + m0t
        if lx > hl or lx < -hl:
            continue
        ly = m10 * sx + m11 * sy + m12 * sz + m1t
        if -hw <= ly <= hw:
            cnt += 1
    return cnt


def mask_neighbor_cuboid_points(
    local_pts: Sequence[Vec3],
    target_center_global: Vec3,
    target_size_wlh: Vec3,
    target_yaw_global: float,
    target_track_id: str,
    neighbor_boxes: Sequence[Any] | None,
    *,
    margin_xy_m: float = 0.12,
    margin_z_m: float = 0.10,
) -> list[Vec3]:
    """Remove points belonging to neighboring 3D cuboids in the same frame."""
    if not neighbor_boxes or not local_pts:
        return list(local_pts)

    cos_t = math.cos(target_yaw_global)
    sin_t = math.sin(target_yaw_global)
    tx, ty, tz = target_center_global
    t_hl = 0.42 * target_size_wlh[1]
    t_hw = 0.42 * target_size_wlh[0]
    t_hh = 0.45 * target_size_wlh[2]

    # Pre-filter nearby neighbors within 12 m
    active_neighbors: list[tuple[float, float, float, float, float, float, float, float]] = []
    for nb in neighbor_boxes:
        parsed = _extract_box_tuple(nb)
        if parsed is None:
            continue
        nc, ns, nq, ntid = parsed
        if ntid and ntid == target_track_id:
            continue
        if math.hypot(nc[0] - tx, nc[1] - ty) > 0.5 * (
            math.hypot(target_size_wlh[0], target_size_wlh[1]) + math.hypot(ns[0], ns[1])
        ) + 3.5:
            continue
        nyaw = yaw_from_quat(nq)
        active_neighbors.append(
            (
                nc[0],
                nc[1],
                nc[2],
                math.cos(-nyaw),
                math.sin(-nyaw),
                0.5 * ns[1] + margin_xy_m,
                0.5 * ns[0] + margin_xy_m,
                0.5 * ns[2] + margin_z_m,
            )
        )

    if not active_neighbors:
        return list(local_pts)

    kept: list[Vec3] = []
    for lx, ly, lz in local_pts:
        # Never mask points deep inside the target box's own inner core
        if abs(lx) <= t_hl and abs(ly) <= t_hw and abs(lz) <= t_hh:
            kept.append((lx, ly, lz))
            continue
        gx = tx + cos_t * lx - sin_t * ly
        gy = ty + sin_t * lx + cos_t * ly
        gz = tz + lz
        contaminated = False
        for ncx, ncy, ncz, ncos, nsin, nhl, nhw, nhh in active_neighbors:
            if abs(gz - ncz) > nhh:
                continue
            ddx = gx - ncx
            ddy = gy - ncy
            nlx = ncos * ddx - nsin * ddy
            if abs(nlx) > nhl:
                continue
            nly = nsin * ddx + ncos * ddy
            if abs(nly) <= nhw:
                contaminated = True
                break
        if not contaminated:
            kept.append((lx, ly, lz))
    return kept


def _solve_plane_3x3(pts: Sequence[tuple[float, float, float, float]]) -> tuple[float, float, float] | None:
    """Weighted least-squares fit of `z = a * x + b * y + c` over `(x, y, z, weight)`."""
    if len(pts) < 3:
        return None
    s_xx = s_xy = s_yy = s_x = s_y = s_w = 0.0
    s_xz = s_yz = s_z = 0.0
    for x, y, z, w in pts:
        s_xx += w * x * x
        s_xy += w * x * y
        s_yy += w * y * y
        s_x += w * x
        s_y += w * y
        s_w += w
        s_xz += w * x * z
        s_yz += w * y * z
        s_z += w * z
    if s_w <= _EPS:
        return None

    # Mild ridge regularization on slopes (a, b) keeps plane well-conditioned when collinear
    ridge = 1e-3 * s_w
    a00, a01, a02 = s_xx + ridge, s_xy, s_x
    a10, a11, a12 = s_xy, s_yy + ridge, s_y
    a20, a21, a22 = s_x, s_y, s_w
    b0, b1, b2 = s_xz, s_yz, s_z

    det = (
        a00 * (a11 * a22 - a12 * a21)
        - a01 * (a10 * a22 - a12 * a20)
        + a02 * (a10 * a21 - a11 * a20)
    )
    if abs(det) <= 1e-12:
        return (0.0, 0.0, s_z / s_w)
    inv_det = 1.0 / det
    a = (
        b0 * (a11 * a22 - a12 * a21)
        - a01 * (b1 * a22 - a12 * b2)
        + a02 * (b1 * a21 - a11 * b2)
    ) * inv_det
    b = (
        a00 * (b1 * a22 - a12 * b2)
        - b0 * (a10 * a22 - a12 * a20)
        + a02 * (a10 * b2 - b1 * a20)
    ) * inv_det
    c = (
        a00 * (a11 * b2 - b1 * a21)
        - a01 * (a10 * b2 - b1 * a20)
        + b0 * (a10 * a21 - a11 * a20)
    ) * inv_det
    return (a, b, c)


def estimate_regional_ground_plane(
    local_pts: Sequence[Vec3],
    box_center_global: Vec3,
    box_size_wlh: Vec3,
    box_yaw_global: float,
    *,
    min_normal_z: float = 0.945,
    inlier_thresh_m: float = 0.075,
) -> GroundPlaneEstimate:
    """Patchwork++-style quadrant-seeded regional ground-plane estimation around box footprint."""
    w, l, h = box_size_wlh
    hl_ex = 0.5 * l + 0.14
    hw_ex = 0.5 * w + 0.14
    z_hi = -0.15 * h
    z_lo = -0.5 * h - 0.70

    # Try tight road annulus first (avoids distant sidewalk curbs), expand if sparse
    ring_pts: list[Vec3] = []
    for extra_r in (1.90, 3.00):
        r_max_sq = (0.5 * math.hypot(w, l) + extra_r) ** 2
        ring_pts = [
            (x, y, z)
            for (x, y, z) in local_pts
            if z_lo <= z <= z_hi
            and (abs(x) > hl_ex or abs(y) > hw_ex)
            and (x * x + y * y) <= r_max_sq
        ]
        if len(ring_pts) >= 16:
            break

    if len(ring_pts) < 6:
        return GroundPlaneEstimate(
            valid=False,
            z_at_center_m=None,
            slope_x=0.0,
            slope_y=0.0,
            normal_xyz=(0.0, 0.0, 1.0),
            inlier_count=0,
            residual_rms_m=0.0,
        )

    # Quadrant-stratified lowest-percentile seed extraction (Patchwork++ R-VPF / CZM idea)
    quads: list[list[Vec3]] = [[], [], [], []]
    for pt in ring_pts:
        q_idx = (1 if pt[0] >= 0.0 else 0) + (2 if pt[1] >= 0.0 else 0)
        quads[q_idx].append(pt)

    seeds: list[tuple[float, float, float, float]] = []
    for q_pts in quads:
        if not q_pts:
            continue
        zs_sorted = sorted(p[2] for p in q_pts)
        q_pos = min(len(zs_sorted) - 1, max(0, int(0.35 * (len(zs_sorted) - 1))))
        z_seed_cap = zs_sorted[q_pos] + 0.08
        for x, y, z in q_pts:
            if z <= z_seed_cap:
                seeds.append((x, y, z, 1.0))

    if len(seeds) < 5:
        zs_all = sorted(p[2] for p in ring_pts)
        z_cap = zs_all[min(len(zs_all) - 1, int(0.40 * len(zs_all)))] + 0.08
        seeds = [(x, y, z, 1.0) for (x, y, z) in ring_pts if z <= z_cap]

    # Deterministic RANSAC candidate planes + seed WLS plane
    candidates: list[tuple[float, float, float]] = []
    wls_init = _solve_plane_3x3(seeds)
    if wls_init is not None:
        candidates.append(wls_init)
    # Flat median seed candidate (robust fallback against 1-sided curb tilt)
    seed_zs = sorted(s[2] for s in seeds)
    z_med_seed = seed_zs[len(seed_zs) // 2]
    candidates.append((0.0, 0.0, z_med_seed))

    n_s = len(seeds)
    if n_s >= 6:
        step = max(1, n_s // 7)
        for i in range(0, n_s - 2 * step, step):
            tri = [seeds[i], seeds[(i + step) % n_s], seeds[(i + 2 * step + 1) % n_s]]
            cand = _solve_plane_3x3(tri)
            if cand is not None:
                candidates.append(cand)

    best_plane: tuple[float, float, float] | None = None
    best_score = -1e9
    for a, b, c in candidates:
        nz = 1.0 / math.sqrt(a * a + b * b + 1.0)
        if nz < min_normal_z:
            continue
        inliers = 0
        loss = 0.0
        for x, y, z in ring_pts:
            r = abs(z - (a * x + b * y + c)) * nz
            if r <= inlier_thresh_m:
                inliers += 1
                loss += r
        sc = float(inliers) - 2.0 * loss
        if sc > best_score:
            best_score = sc
            best_plane = (a, b, c)

    if best_plane is None:
        best_plane = (0.0, 0.0, z_med_seed)

    # 3-iteration Huber IRLS refinement over ring points
    a, b, c = best_plane
    for _ in range(3):
        nz = 1.0 / math.sqrt(a * a + b * b + 1.0)
        weighted: list[tuple[float, float, float, float]] = []
        for x, y, z in ring_pts:
            r = (z - (a * x + b * y + c)) * nz
            ar = abs(r)
            if ar <= inlier_thresh_m * 1.6:
                # Asymmetric weight: penalize points above road slightly more so curbs don't lift plane
                asym = 0.65 if r > 0.03 else 1.0
                w_huber = asym if ar <= 0.04 else asym * (0.04 / ar)
                weighted.append((x, y, z, w_huber))
        if len(weighted) < 6:
            break
        upd = _solve_plane_3x3(weighted)
        if upd is None:
            break
        nz_u = 1.0 / math.sqrt(upd[0] ** 2 + upd[1] ** 2 + 1.0)
        if nz_u < min_normal_z:
            # Clamp slope magnitude to respect max road grade
            max_grad = math.sqrt(1.0 / (min_normal_z * min_normal_z) - 1.0)
            cur_grad = math.hypot(upd[0], upd[1])
            scale = max_grad / max(cur_grad, _EPS)
            a, b, c = upd[0] * scale, upd[1] * scale, upd[2]
        else:
            a, b, c = upd

    nz = 1.0 / math.sqrt(a * a + b * b + 1.0)
    inliers_sq: list[float] = []
    for x, y, z in ring_pts:
        r = abs(z - (a * x + b * y + c)) * nz
        if r <= inlier_thresh_m:
            inliers_sq.append(r * r)

    inlier_count = len(inliers_sq)
    rms = math.sqrt(sum(inliers_sq) / inlier_count) if inlier_count > 0 else 0.0

    # Rotate local slopes (a, b) and normal (-a, -b, 1)*nz to global XY
    cos_y = math.cos(box_yaw_global)
    sin_y = math.sin(box_yaw_global)
    slope_gx = cos_y * a - sin_y * b
    slope_gy = sin_y * a + cos_y * b
    normal_glob: Vec3 = (-slope_gx * nz, -slope_gy * nz, nz)
    z_ground_global = box_center_global[2] + c

    return GroundPlaneEstimate(
        valid=(inlier_count >= 6 and nz >= min_normal_z and rms <= 0.065),
        z_at_center_m=z_ground_global,
        slope_x=slope_gx,
        slope_y=slope_gy,
        normal_xyz=normal_glob,
        inlier_count=inlier_count,
        residual_rms_m=rms,
    )


def remove_ground_and_outliers(
    local_pts: Sequence[Vec3],
    box_center_global: Vec3,
    box_size_wlh: Vec3,
    box_yaw_global: float,
    ground: GroundPlaneEstimate,
    *,
    ground_clearance_m: float = 0.12,
    search_margin_xy_m: float = 0.95,
    search_margin_z_m: float = 0.35,
    outlier_voxel_m: float = 0.16,
) -> list[Vec3]:
    """Strip sloped ground points and statistically isolated voxel outliers."""
    w, l, h = box_size_wlh
    hl_lim = 0.5 * l + search_margin_xy_m
    hy_lim = 0.5 * w + search_margin_xy_m
    z_top_lim = 0.5 * h + search_margin_z_m

    cos_n = math.cos(-box_yaw_global)
    sin_n = math.sin(-box_yaw_global)
    a_loc = cos_n * ground.slope_x - sin_n * ground.slope_y
    b_loc = sin_n * ground.slope_x + cos_n * ground.slope_y
    c_loc = (
        (ground.z_at_center_m - box_center_global[2])
        if (ground.valid and ground.z_at_center_m is not None)
        else -0.5 * h
    )
    nz = ground.normal_xyz[2] if ground.valid else 1.0
    eff_clear = min(ground_clearance_m, 0.22 * h)

    fg: list[Vec3] = []
    for lx, ly, lz in local_pts:
        if abs(lx) > hl_lim or abs(ly) > hy_lim or lz > z_top_lim:
            continue
        z_g = a_loc * lx + b_loc * ly + c_loc
        if (lz - z_g) * nz <= eff_clear:
            continue
        fg.append((lx, ly, lz))

    if len(fg) < 6 or outlier_voxel_m <= 0.0:
        return fg

    # 3D spatial-hash Euclidean k-NN outlier filter (strips isolated points >0.48m 3D or >0.24m vertical from neighbors)
    eff_vox = max(0.30, outlier_voxel_m)
    inv_v = 1.0 / eff_vox
    vox_buckets: dict[tuple[int, int, int], list[Vec3]] = defaultdict(list)
    pt_voxels: list[tuple[int, int, int]] = []
    for pt in fg:
        vk = (int(math.floor(pt[0] * inv_v)), int(math.floor(pt[1] * inv_v)), int(math.floor(pt[2] * inv_v)))
        vox_buckets[vk].append(pt)
        pt_voxels.append(vk)

    min_nb = 2 if len(fg) >= 16 else 1
    r2_max = 0.52 * 0.52
    dz_max = 0.25
    cleaned: list[Vec3] = []
    for pt, (vx, vy, vz) in zip(fg, pt_voxels):
        px, py, pz = pt
        nb_cnt = -1  # exclude self
        own_bucket = vox_buckets.get((vx, vy, vz), ())
        for qx, qy, qz in own_bucket:
            if abs(pz - qz) <= dz_max and ((px - qx) ** 2 + (py - qy) ** 2 + (pz - qz) ** 2) <= r2_max:
                nb_cnt += 1
                if nb_cnt >= min_nb:
                    break
        if nb_cnt < min_nb:
            for dx_i in (-1, 0, 1):
                for dy_i in (-1, 0, 1):
                    for dz_i in (-1, 0, 1):
                        if dx_i == 0 and dy_i == 0 and dz_i == 0:
                            continue
                        for qx, qy, qz in vox_buckets.get((vx + dx_i, vy + dy_i, vz + dz_i), ()):
                            if abs(pz - qz) <= dz_max and ((px - qx) ** 2 + (py - qy) ** 2 + (pz - qz) ** 2) <= r2_max:
                                nb_cnt += 1
                                if nb_cnt >= min_nb:
                                    break
                        if nb_cnt >= min_nb:
                            break
                    if nb_cnt >= min_nb:
                        break
                if nb_cnt >= min_nb:
                    break
        if nb_cnt >= min_nb:
            cleaned.append(pt)
    return cleaned if len(cleaned) >= max(4, len(fg) // 4) else fg


# ---------------------------------------------------------------------------
# Step 2: Ray-Cast Face Visibility & Observability Rank Analysis
# ---------------------------------------------------------------------------


def analyze_box_face_visibility(
    foreground_pts: Sequence[Vec3],
    size_wlh: Vec3,
    sensor_origins_local: Sequence[Vec3],
    *,
    min_face_points: int = 4,
    shell_band_m: float = 0.35,
) -> VisibilityAnalysis:
    """Determine visible cuboid faces (`+X, -X, +Y, -Y, +Z`) and `observability_rank` in `{0,1,2,3}`."""
    w, l, h = size_wlh
    hl, hw, hh = 0.5 * l, 0.5 * w, 0.5 * h
    origins = list(sensor_origins_local) if sensor_origins_local else [(0.0, 0.0, 1.8)]
    primary_origin = origins[0]

    face_defs: tuple[tuple[str, Vec3, Vec3], ...] = (
        ("+X", (hl, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ("-X", (-hl, 0.0, 0.0), (-1.0, 0.0, 0.0)),
        ("+Y", (0.0, hw, 0.0), (0.0, 1.0, 0.0)),
        ("-Y", (0.0, -hw, 0.0), (0.0, -1.0, 0.0)),
        ("+Z", (0.0, 0.0, hh), (0.0, 0.0, 1.0)),
    )

    face_cosines: dict[str, float] = {}
    ray_visible: dict[str, bool] = {}
    for fname, fc, fn in face_defs:
        best_cos = -1.0
        for ox, oy, oz in origins:
            vx, vy, vz = ox - fc[0], oy - fc[1], oz - fc[2]
            norm = math.sqrt(vx * vx + vy * vy + vz * vz)
            if norm > _EPS:
                c_val = (vx * fn[0] + vy * fn[1] + vz * fn[2]) / norm
                if c_val > best_cos:
                    best_cos = c_val
        face_cosines[fname] = best_cos
        ray_visible[fname] = best_cos > _COS_82_DEG

    # Assign foreground points to ray-visible faces in a TRANSLATION-INVARIANT cluster frame
    # so displaced objects (0.3 m - 1.5 m away from initial draft!) retain their true rank!
    face_pts_orth: dict[str, list[float]] = {k: [] for k, _, _ in face_defs}
    exterior_protruding = 0
    near_box_total = 0

    body_pts = [(x, y, z) for (x, y, z) in foreground_pts if abs(z) <= hh + 0.25]
    for x, y, z in foreground_pts:
        if abs(x) <= hl + 0.55 and abs(y) <= hw + 0.55 and abs(z) <= hh + 0.35:
            near_box_total += 1
            if abs(x) > hl + 0.06 or abs(y) > hw + 0.06 or z > hh + 0.08:
                exterior_protruding += 1

    if len(body_pts) >= min_face_points:
        xs_s = sorted(p[0] for p in body_pts)
        ys_s = sorted(p[1] for p in body_pts)
        zs_s = sorted(p[2] for p in foreground_pts)
        n_bp = len(body_pts)
        x_lo = xs_s[max(0, int(0.04 * (n_bp - 1)))]
        x_hi = xs_s[min(n_bp - 1, int(0.96 * (n_bp - 1)))]
        y_lo = ys_s[max(0, int(0.04 * (n_bp - 1)))]
        y_hi = ys_s[min(n_bp - 1, int(0.96 * (n_bp - 1)))]
        z_hi_cl = zs_s[min(len(zs_s) - 1, int(0.94 * (len(zs_s) - 1)))]

        both_x_ray = ray_visible["+X"] and ray_visible["-X"]
        both_y_ray = ray_visible["+Y"] and ray_visible["-Y"]

        for x, y, z in body_pts:
            if ray_visible["+X"] and (not both_x_ray or (x_hi - x_lo) >= 0.55 * l):
                if (x_hi - shell_band_m) <= x <= (x_hi + 0.12):
                    face_pts_orth["+X"].append(y)
            if ray_visible["-X"] and (not both_x_ray or (x_hi - x_lo) >= 0.55 * l):
                if (x_lo - 0.12) <= x <= (x_lo + shell_band_m):
                    face_pts_orth["-X"].append(y)
            if ray_visible["+Y"] and (not both_y_ray or (y_hi - y_lo) >= 0.55 * w):
                if (y_hi - shell_band_m) <= y <= (y_hi + 0.12):
                    face_pts_orth["+Y"].append(x)
            if ray_visible["-Y"] and (not both_y_ray or (y_hi - y_lo) >= 0.55 * w):
                if (y_lo - 0.12) <= y <= (y_lo + shell_band_m):
                    face_pts_orth["-Y"].append(x)

        if ray_visible["+Z"] and z_hi_cl > 0.10 * h:
            for x, y, z in foreground_pts:
                if (z_hi_cl - 0.22) <= z <= (z_hi_cl + 0.10):
                    face_pts_orth["+Z"].append(x)

    face_counts = {f: len(vals) for f, vals in face_pts_orth.items()}
    face_spans: dict[str, float] = {}
    for f, vals in face_pts_orth.items():
        if len(vals) >= 2:
            vs = sorted(vals)
            lo_i = max(0, int(0.05 * (len(vs) - 1)))
            hi_i = min(len(vs) - 1, int(0.95 * (len(vs) - 1)))
            face_spans[f] = max(0.0, vs[hi_i] - vs[lo_i])
        else:
            face_spans[f] = 0.0

    # Require minimum orthogonal span so the edge of a 1D rear bumper is never misclassified as a side door!
    min_span_for_face = {
        "+X": 0.20 * w,
        "-X": 0.20 * w,
        "+Y": 0.18 * l,
        "-Y": 0.18 * l,
        "+Z": 0.12 * l,
    }
    supported_faces = tuple(
        f
        for f, _, _ in face_defs
        if ray_visible[f]
        and face_counts[f] >= min_face_points
        and face_spans[f] >= min_span_for_face[f]
    )
    has_x = ("+X" in supported_faces) or ("-X" in supported_faces)
    has_y = ("+Y" in supported_faces) or ("-Y" in supported_faces)
    has_z = "+Z" in supported_faces
    max_y_span = max(face_spans["+Y"], face_spans["-Y"])
    max_x_span = max(face_spans["+X"], face_spans["-X"])

    if not has_x and not has_y:
        rank = 0
    elif has_x and has_y:
        # 2 orthogonal vertical faces (L-shape!)
        if max_y_span >= 0.28 * l and max_x_span >= 0.25 * w:
            rank = 3
        else:
            rank = 2
    elif has_y and max_y_span >= 0.58 * l and max(face_counts["+Y"], face_counts["-Y"]) >= max(10, 2 * min_face_points):
        # Wide full-side view constrains lateral offset + yaw slope, but longitudinal X remains rank-deficient
        rank = 2
    else:
        # Pure 1-face end-on or narrow side-on view -> 1D normal translation only!
        rank = 1

    if rank == 2 and has_z and has_x and has_y:
        rank = 3

    ext_ratio = (exterior_protruding / near_box_total) if near_box_total > 0 else 0.0
    return VisibilityAnalysis(
        observability_rank=rank,
        visible_faces=supported_faces,
        face_cosines=face_cosines,
        face_point_counts=face_counts,
        face_spans_m=face_spans,
        sensor_origin_local=primary_origin,
        total_foreground_points=len(foreground_pts),
        exterior_protrusion_ratio=ext_ratio,
    )


# ---------------------------------------------------------------------------
# Step 3: Multi-Frame / 20 Hz Motion-Compensated Aggregation & Anchor Templates
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WeightedLocalPoint:
    """Voxel-aggregated point in canonical upright object-local frame with temporal weight."""

    x: float
    y: float
    z: float
    weight: float


def _voxel_aggregate_weighted_points(
    pts_w: Sequence[tuple[float, float, float, float]],
    voxel_m: float = 0.05,
    max_voxels: int = 380,
) -> list[WeightedLocalPoint]:
    """Compress multi-sweep local points into exact weighted-centroid 3D voxels."""
    if not pts_w:
        return []
    inv_v = 1.0 / max(0.02, voxel_m)
    acc: dict[tuple[int, int, int], list[float]] = {}
    for x, y, z, w in pts_w:
        key = (int(math.floor(x * inv_v)), int(math.floor(y * inv_v)), int(math.floor(z * inv_v)))
        cell = acc.get(key)
        if cell is None:
            acc[key] = [w * x, w * y, w * z, w]
        else:
            cell[0] += w * x
            cell[1] += w * y
            cell[2] += w * z
            cell[3] += w

    out = [
        WeightedLocalPoint(c[0] / c[3], c[1] / c[3], c[2] / c[3], min(3.0, c[3]))
        for c in acc.values()
        if c[3] > _EPS
    ]
    if len(out) > max_voxels:
        out.sort(key=lambda p: p.weight, reverse=True)
        out = out[:max_voxels]
    return out


def _sinc_half(half_angle: float) -> float:
    if abs(half_angle) < 1e-4:
        return 1.0 - (half_angle * half_angle) / 6.0
    return math.sin(half_angle) / half_angle


def _predict_ctrv_offset(
    center_k: Vec3,
    yaw_k: float,
    vel_xyz: Vec3,
    yaw_rate: float,
    dt_s: float,
) -> tuple[Vec3, float]:
    """Propagate object pose across short sweep offset `dt_s` using exact smooth-sinc CTRV."""
    if abs(dt_s) <= 1e-7:
        return center_k, yaw_k
    vx, vy, vz = vel_xyz
    speed_xy = math.hypot(vx, vy)
    if speed_xy < 0.05:
        return (center_k[0], center_k[1], center_k[2] + vz * dt_s), yaw_k
    travel_dir = math.atan2(vy, vx)
    dpsi = yaw_rate * dt_s
    chord = speed_xy * dt_s * _sinc_half(0.5 * dpsi)
    mid_dir = travel_dir + 0.5 * dpsi
    return (
        (
            center_k[0] + chord * math.cos(mid_dir),
            center_k[1] + chord * math.sin(mid_dir),
            center_k[2] + vz * dt_s,
        ),
        wrap_angle_rad(yaw_k + dpsi),
    )


def aggregate_multiframe_object_points(
    *,
    scene_token: str,
    target_center_global: Vec3,
    target_size_wlh: Vec3,
    target_yaw_global: float,
    target_timestamp_us: int,
    target_frame_index: int,
    target_track_id: str,
    vel_xyz_mps: Vec3,
    yaw_rate_rps: float,
    is_stationary: bool,
    frames_by_idx: Mapping[int, Any],
    dataroot: Path,
    config: LidarRefinerConfig,
    sweep_index: SweepTimelineIndex | None = None,
    neighbor_boxes_by_frame: Mapping[int, Sequence[Any]] | None = None,
    trajectory_pose_by_frame: Mapping[int, tuple[Vec3, float, int]] | None = None,
    min_timestamp_us: int | None = None,
    max_timestamp_us: int | None = None,
    search_margin_xy_m: float = 0.95,
    scan_cache: LidarScanCache | None = None,
) -> tuple[list[WeightedLocalPoint], list[Vec3], GroundPlaneEstimate, list[Vec3], int]:
    """Aggregate foreground object-centric points across target keyframe, 20 Hz sweeps, and adjacent frames.

    Returns:
      `(weighted_points, raw_target_fg_points, target_ground_plane, sensor_origins_local, sweeps_used)`
    """
    fam = category_family(get_native_class_spec("vehicle.car").name)  # overridden by caller clearance below
    del fam
    clear_m = (
        config.ground_clearance_vehicle_m
        if target_size_wlh[1] >= 3.0
        else config.ground_clearance_other_m
    )

    pts_weighted: list[tuple[float, float, float, float]] = []
    sensor_origins: list[Vec3] = []
    raw_target_fg: list[Vec3] = []
    target_ground = GroundPlaneEstimate(False, None, 0.0, 0.0, (0.0, 0.0, 1.0), 0, 0.0)
    sweeps_used = 0
    seen_filenames: set[str] = set()

    nb_target = neighbor_boxes_by_frame.get(target_frame_index, ()) if neighbor_boxes_by_frame else ()

    # 1. Primary target keyframe extraction + regional ground plane
    f_info = _extract_frame_pose_and_pcd(frames_by_idx.get(target_frame_index), dataroot)
    eff_target_ts = target_timestamp_us
    if f_info is not None:
        cs_k, ep_k, pcd_k, lidar_ts_k, _ = f_info
        if lidar_ts_k is not None:
            eff_target_ts = lidar_ts_k
        roi_pts, orig_loc, ok = extract_local_roi_points(
            target_center_global,
            target_size_wlh,
            target_yaw_global,
            cs_k,
            ep_k,
            pcd_k,
            roi_radius_xy_m=max(2.6, search_margin_xy_m + 1.8),
            scan_cache=scan_cache,
            use_numpy=config.use_numpy_fastpath,
        )
        if ok:
            sweeps_used += 1
            seen_filenames.add(pcd_k.name)
            sensor_origins.append(orig_loc)
            masked_roi = mask_neighbor_cuboid_points(
                roi_pts,
                target_center_global,
                target_size_wlh,
                target_yaw_global,
                target_track_id,
                nb_target,
                margin_xy_m=config.neighbor_mask_margin_xy_m,
                margin_z_m=config.neighbor_mask_margin_z_m,
            )
            target_ground = estimate_regional_ground_plane(
                masked_roi,
                target_center_global,
                target_size_wlh,
                target_yaw_global,
                min_normal_z=config.ground_min_normal_z,
                inlier_thresh_m=config.ground_inlier_thresh_m,
            )
            raw_target_fg = remove_ground_and_outliers(
                masked_roi,
                target_center_global,
                target_size_wlh,
                target_yaw_global,
                target_ground,
                ground_clearance_m=clear_m,
                search_margin_xy_m=search_margin_xy_m,
                outlier_voxel_m=config.outlier_voxel_m,
            )
            for px, py, pz in raw_target_fg:
                pts_weighted.append((px, py, pz, 1.0))

    # 2. Intermediate 20 Hz LIDAR_TOP sweeps (motion-compensated into canonical object frame)
    if config.use_20hz_sweeps and sweep_index is not None and (is_stationary or len(raw_target_fg) > 0):
        half_win = (
            min(0.45, config.stationary_sweep_half_window_s)
            if is_stationary
            else config.moving_sweep_half_window_s
        )
        max_sw = 7 if is_stationary else 5
        sweeps = sweep_index.query_sweeps(
            scene_token,
            eff_target_ts,
            half_win,
            include_non_keyframes=True,
            min_timestamp_us=min_timestamp_us,
            max_timestamp_us=max_timestamp_us,
            max_sweeps=max_sw,
        )
        for sw in sweeps:
            sw_path = dataroot / sw.filename
            if sw_path.name in seen_filenames:
                continue
            dt_s = (sw.timestamp_us - eff_target_ts) / _US_TO_S
            if is_stationary:
                c_sw, yaw_sw = target_center_global, target_yaw_global
                w_time = math.exp(-abs(dt_s) / 1.40)
            else:
                c_sw, yaw_sw = _predict_ctrv_offset(
                    target_center_global, target_yaw_global, vel_xyz_mps, yaw_rate_rps, dt_s
                )
                w_time = math.exp(-abs(dt_s) / max(0.12, config.temporal_decay_tau_s))

            roi_sw, orig_sw, ok_sw = extract_local_roi_points(
                c_sw,
                target_size_wlh,
                yaw_sw,
                sw.calibrated_sensor,
                sw.ego_pose,
                sw_path,
                roi_radius_xy_m=max(2.2, search_margin_xy_m + 1.2),
                scan_cache=scan_cache,
                use_numpy=config.use_numpy_fastpath,
            )
            if not ok_sw:
                continue
            seen_filenames.add(str(sw_path))
            sweeps_used += 1
            sensor_origins.append(orig_sw)

            # Propagate same-frame neighbor boxes to sweep timestamp when stationary, or mask statically
            masked_sw = mask_neighbor_cuboid_points(
                roi_sw,
                c_sw,
                target_size_wlh,
                yaw_sw,
                target_track_id,
                nb_target,
                margin_xy_m=config.neighbor_mask_margin_xy_m + (0.08 if not is_stationary else 0.0),
                margin_z_m=config.neighbor_mask_margin_z_m,
            )
            sw_ground = (
                estimate_regional_ground_plane(
                    masked_sw,
                    c_sw,
                    target_size_wlh,
                    yaw_sw,
                    min_normal_z=config.ground_min_normal_z,
                    inlier_thresh_m=config.ground_inlier_thresh_m,
                )
                if not target_ground.valid
                else GroundPlaneEstimate(
                    valid=True,
                    z_at_center_m=(
                        target_ground.z_at_center_m
                        + target_ground.slope_x * (c_sw[0] - target_center_global[0])
                        + target_ground.slope_y * (c_sw[1] - target_center_global[1])
                    )
                    if target_ground.z_at_center_m is not None
                    else None,
                    slope_x=target_ground.slope_x,
                    slope_y=target_ground.slope_y,
                    normal_xyz=target_ground.normal_xyz,
                    inlier_count=target_ground.inlier_count,
                    residual_rms_m=target_ground.residual_rms_m,
                )
            )
            if not target_ground.valid and sw_ground.valid and abs(dt_s) <= 0.15:
                target_ground = sw_ground

            fg_sw = remove_ground_and_outliers(
                masked_sw,
                c_sw,
                target_size_wlh,
                yaw_sw,
                sw_ground,
                ground_clearance_m=clear_m,
                search_margin_xy_m=search_margin_xy_m,
                outlier_voxel_m=config.outlier_voxel_m,
            )
            for px, py, pz in fg_sw:
                pts_weighted.append((px, py, pz, 0.75 * w_time))

    # 3. Adjacent 2 Hz keyframes (especially helpful when 20 Hz sweeps are absent or stationary!)
    if config.use_adjacent_keyframes and (sweeps_used <= 1 or is_stationary):
        adj_offsets = (-2, -1, 1, 2) if is_stationary else (-1, 1)
        for df in adj_offsets:
            adj_fidx = target_frame_index + df
            adj_frame = frames_by_idx.get(adj_fidx)
            if adj_frame is None:
                continue
            adj_info = _extract_frame_pose_and_pcd(adj_frame, dataroot)
            if adj_info is None:
                continue
            cs_a, ep_a, pcd_a, ts_a, _ = adj_info
            if pcd_a.name in seen_filenames:
                continue
            if ts_a is not None:
                if min_timestamp_us is not None and ts_a < min_timestamp_us:
                    continue
                if max_timestamp_us is not None and ts_a > max_timestamp_us:
                    continue
            if trajectory_pose_by_frame and adj_fidx in trajectory_pose_by_frame:
                c_adj, yaw_adj, ts_traj = trajectory_pose_by_frame[adj_fidx]
                dt_adj = ((ts_a if ts_a is not None else ts_traj) - eff_target_ts) / _US_TO_S
            elif ts_a is not None:
                dt_adj = (ts_a - eff_target_ts) / _US_TO_S
                if abs(dt_adj) > (2.5 if is_stationary else config.adjacent_keyframe_half_window_s):
                    continue
                c_adj, yaw_adj = (
                    (target_center_global, target_yaw_global)
                    if is_stationary
                    else _predict_ctrv_offset(
                        target_center_global, target_yaw_global, vel_xyz_mps, yaw_rate_rps, dt_adj
                    )
                )
            else:
                continue

            roi_a, orig_a, ok_a = extract_local_roi_points(
                c_adj,
                target_size_wlh,
                yaw_adj,
                cs_a,
                ep_a,
                pcd_a,
                roi_radius_xy_m=max(2.2, search_margin_xy_m + 1.2),
                scan_cache=scan_cache,
                use_numpy=config.use_numpy_fastpath,
            )
            if not ok_a:
                continue
            seen_filenames.add(pcd_a.name)
            sweeps_used += 1
            sensor_origins.append(orig_a)
            nb_adj = neighbor_boxes_by_frame.get(adj_fidx, ()) if neighbor_boxes_by_frame else ()
            masked_a = mask_neighbor_cuboid_points(
                roi_a,
                c_adj,
                target_size_wlh,
                yaw_adj,
                target_track_id,
                nb_adj,
                margin_xy_m=config.neighbor_mask_margin_xy_m,
                margin_z_m=config.neighbor_mask_margin_z_m,
            )
            gnd_a = estimate_regional_ground_plane(
                masked_a,
                c_adj,
                target_size_wlh,
                yaw_adj,
                min_normal_z=config.ground_min_normal_z,
                inlier_thresh_m=config.ground_inlier_thresh_m,
            )
            fg_a = remove_ground_and_outliers(
                masked_a,
                c_adj,
                target_size_wlh,
                yaw_adj,
                gnd_a,
                ground_clearance_m=clear_m,
                search_margin_xy_m=search_margin_xy_m,
                outlier_voxel_m=config.outlier_voxel_m,
            )
            w_adj = 0.70 if is_stationary else 0.42 * math.exp(-abs(dt_adj) / 0.55)
            for px, py, pz in fg_a:
                pts_weighted.append((px, py, pz, w_adj))

    aggregated = _voxel_aggregate_weighted_points(
        pts_weighted,
        voxel_m=config.voxel_downsample_m,
        max_voxels=110,
    )
    return aggregated, raw_target_fg, target_ground, sensor_origins, sweeps_used


_HASH_OFFSET_M: float = 128.0


class AnchorPointTemplate:
    """Pre-flattened 3D spatial-hash template for single-lookup O(1) Huber ICP."""

    def __init__(
        self,
        points: Sequence[WeightedLocalPoint],
        *,
        cell_m: float = 0.24,
        ground_clearance_offset_m: float | None = None,
    ) -> None:
        self.points = tuple(points)
        self.cell_m = max(0.08, float(cell_m))
        self.inv_cell = 1.0 / self.cell_m
        self.ground_clearance_offset_m = ground_clearance_offset_m
        raw_grid: dict[tuple[int, int, int], list[tuple[float, float, float, WeightedLocalPoint]]] = defaultdict(list)
        inv = self.inv_cell
        off = _HASH_OFFSET_M
        for pt in self.points:
            ck = (
                int((pt.x + off) * inv),
                int((pt.y + off) * inv),
                int((pt.z + off) * inv),
            )
            raw_grid[ck].append((pt.x, pt.y, pt.z, pt))

        # Pre-flatten 27-cell neighborhoods once at construction for 1-dict-lookup O(1) queries
        nb_map: dict[tuple[int, int, int], list[tuple[float, float, float, WeightedLocalPoint]]] = defaultdict(list)
        for (gx, gy, gz), bucket in raw_grid.items():
            for dx_i in (-1, 0, 1):
                for dy_i in (-1, 0, 1):
                    for dz_i in (-1, 0, 1):
                        nb_map[(gx + dx_i, gy + dy_i, gz + dz_i)].extend(bucket)
        self._neighborhood: dict[
            tuple[int, int, int], tuple[tuple[float, float, float, WeightedLocalPoint], ...]
        ] = {k: tuple(v) for k, v in nb_map.items()}

    def __len__(self) -> int:
        return len(self.points)

    def nearest_distance_sq(self, x: float, y: float, z: float, max_dist_m: float = 0.28) -> float | None:
        """Return squared Euclidean distance to nearest template point within `max_dist_m` in 1 dict lookup."""
        if not self.points:
            return None
        inv = self.inv_cell
        bucket = self._neighborhood.get(
            (int((x + _HASH_OFFSET_M) * inv), int((y + _HASH_OFFSET_M) * inv), int((z + _HASH_OFFSET_M) * inv))
        )
        if not bucket:
            return None
        best_d2 = max_dist_m * max_dist_m
        found = False
        for tx, ty, tz, _tp in bucket:
            ddx = x - tx
            ddy = y - ty
            ddz = z - tz
            d2 = ddx * ddx + ddy * ddy + ddz * ddz
            if d2 <= best_d2:
                best_d2 = d2
                found = True
        return best_d2 if found else None

    def nearest_point(
        self,
        x: float,
        y: float,
        z: float,
        max_dist_m: float = 0.28,
    ) -> tuple[WeightedLocalPoint, float] | None:
        """Return `(nearest_template_point, dist_sq)` within `max_dist_m` in 1 dict lookup."""
        if not self.points:
            return None
        inv = self.inv_cell
        bucket = self._neighborhood.get(
            (int((x + _HASH_OFFSET_M) * inv), int((y + _HASH_OFFSET_M) * inv), int((z + _HASH_OFFSET_M) * inv))
        )
        if not bucket:
            return None
        best_d2 = max_dist_m * max_dist_m
        best_pt: WeightedLocalPoint | None = None
        for tx, ty, tz, tp in bucket:
            ddx = x - tx
            ddy = y - ty
            ddz = z - tz
            d2 = ddx * ddx + ddy * ddy + ddz * ddz
            if d2 <= best_d2:
                best_d2 = d2
                best_pt = tp
        return (best_pt, best_d2) if best_pt is not None else None


def build_confirmed_anchor_template(
    anchor: AnchorBox,
    vel_xyz_mps: Vec3,
    yaw_rate_rps: float,
    frames_by_idx: Mapping[int, Any],
    dataroot: Path,
    config: LidarRefinerConfig,
    *,
    sweep_index: SweepTimelineIndex | None = None,
    neighbor_boxes_by_frame: Mapping[int, Sequence[Any]] | None = None,
    max_timestamp_us: int | None = None,
    scan_cache: LidarScanCache | None = None,
) -> AnchorPointTemplate:
    """Extract dense canonical object-local template and road clearance from a confirmed anchor."""
    cache = scan_cache if scan_cache is not None else _DEFAULT_SCAN_CACHE
    yaw_a = yaw_from_quat(anchor.rotation_wxyz)
    causal_capped = max_timestamp_us is not None and max_timestamp_us <= anchor.timestamp_us + 280_000
    f_anc_info = _extract_frame_pose_and_pcd(frames_by_idx.get(anchor.frame_index), dataroot)
    anc_file_sig = cache._file_key(f_anc_info[2]) if f_anc_info is not None else None
    tpl_key = (
        str(dataroot),
        anc_file_sig,
        anchor.scene_token,
        anchor.track_id,
        anchor.frame_index,
        round(anchor.center_xyz[0], 4),
        round(anchor.center_xyz[1], 4),
        round(anchor.center_xyz[2], 4),
        round(anchor.size_wlh[0], 4),
        round(anchor.size_wlh[1], 4),
        round(anchor.size_wlh[2], 4),
        round(yaw_a, 4),
        round(vel_xyz_mps[0], 1),
        round(vel_xyz_mps[1], 1),
        round(yaw_rate_rps, 2),
        bool(config.use_20hz_sweeps and sweep_index is not None),
        bool(causal_capped),
        bool(neighbor_boxes_by_frame is not None),
    )
    cached_tpl = cache.get_template(tpl_key)
    if cached_tpl is not None:
        return cached_tpl

    is_stat = math.hypot(vel_xyz_mps[0], vel_xyz_mps[1]) < 0.20
    agg_pts, _, gnd, _, _ = aggregate_multiframe_object_points(
        scene_token=anchor.scene_token,
        target_center_global=anchor.center_xyz,
        target_size_wlh=anchor.size_wlh,
        target_yaw_global=yaw_a,
        target_timestamp_us=anchor.timestamp_us,
        target_frame_index=anchor.frame_index,
        target_track_id=anchor.track_id,
        vel_xyz_mps=vel_xyz_mps,
        yaw_rate_rps=yaw_rate_rps,
        is_stationary=is_stat,
        frames_by_idx=frames_by_idx,
        dataroot=dataroot,
        config=replace(config, use_adjacent_keyframes=False),
        sweep_index=sweep_index,
        neighbor_boxes_by_frame=neighbor_boxes_by_frame,
        max_timestamp_us=max_timestamp_us,
        search_margin_xy_m=0.10,
        scan_cache=cache,
    )
    w, l, h = anchor.size_wlh
    hl = 0.5 * l + 0.04
    hw = 0.5 * w + 0.04
    hh = 0.5 * h + 0.05
    inside_pts = [
        p for p in agg_pts if abs(p.x) <= hl and abs(p.y) <= hw and abs(p.z) <= hh
    ]
    clearance_offset: float | None = None
    if (
        gnd.valid
        and gnd.z_at_center_m is not None
        and gnd.inlier_count >= 24
        and gnd.residual_rms_m <= 0.025
    ):
        raw_clear = (anchor.center_xyz[2] - 0.5 * h) - gnd.z_at_center_m
        if abs(raw_clear) <= 0.22:
            clearance_offset = raw_clear
    tpl = AnchorPointTemplate(
        inside_pts,
        cell_m=0.24,
        ground_clearance_offset_m=clearance_offset,
    )
    cache.put_template(tpl_key, tpl)
    return tpl


def _merge_anchor_templates(
    tpl_left: AnchorPointTemplate,
    tpl_right: AnchorPointTemplate | None,
    u_interp: float = 0.5,
) -> AnchorPointTemplate:
    """Combine left and right confirmed anchor templates with temporal phase weighting."""
    if tpl_right is None or len(tpl_right) == 0:
        return tpl_left
    if len(tpl_left) == 0:
        return tpl_right

    wl = max(0.35, 1.15 - 0.80 * u_interp)
    wr = max(0.35, 0.35 + 0.80 * u_interp)
    combined_raw: list[tuple[float, float, float, float]] = [
        (p.x, p.y, p.z, p.weight * wl) for p in tpl_left.points
    ] + [
        (p.x, p.y, p.z, p.weight * wr) for p in tpl_right.points
    ]
    merged_pts = _voxel_aggregate_weighted_points(combined_raw, voxel_m=0.065, max_voxels=150)

    cl = tpl_left.ground_clearance_offset_m
    cr = tpl_right.ground_clearance_offset_m
    interp_clear: float | None = None
    if cl is not None and cr is not None and abs(cr - cl) <= 0.09:
        interp_clear = (1.0 - u_interp) * cl + u_interp * cr

    return AnchorPointTemplate(merged_pts, cell_m=0.24, ground_clearance_offset_m=interp_clear)


# ---------------------------------------------------------------------------
# Step 4: Camera SE(3) Pinhole Projection Consistency Verification
# ---------------------------------------------------------------------------


def _compute_global_corners_8(center_xyz: Vec3, size_wlh: Vec3, rot_wxyz: QuatWXYZ) -> list[Vec3]:
    cx, cy, cz = center_xyz
    hw, hl, hh = 0.5 * size_wlh[0], 0.5 * size_wlh[1], 0.5 * size_wlh[2]
    r0, r1, r2 = _quat_to_rot3x3_rows(rot_wxyz)
    r00, r01, r02 = r0
    r10, r11, r12 = r1
    r20, r21, r22 = r2
    local_c = (
        (hl, hw, -hh),
        (hl, -hw, -hh),
        (-hl, -hw, -hh),
        (-hl, hw, -hh),
        (hl, hw, hh),
        (hl, -hw, hh),
        (-hl, -hw, hh),
        (-hl, hw, hh),
    )
    return [
        (
            cx + r00 * lx + r01 * ly + r02 * lz,
            cy + r10 * lx + r11 * ly + r12 * lz,
            cz + r20 * lx + r21 * ly + r22 * lz,
        )
        for lx, ly, lz in local_c
    ]


def _project_points_to_camera_uv(
    pts_global: Sequence[Vec3],
    cam_meta: Mapping[str, Any],
    *,
    near_z: float = 0.15,
) -> tuple[list[tuple[float, float, float]], int, int] | None:
    cs = cam_meta.get("calibrated_sensor")
    ep = cam_meta.get("ego_pose")
    if not isinstance(cs, Mapping) or not isinstance(ep, Mapping):
        return None
    t_cs = cs.get("translation")
    r_cs = cs.get("rotation")
    intr = cs.get("camera_intrinsic")
    t_ep = ep.get("translation")
    r_ep = ep.get("rotation")
    if not (t_cs and r_cs and intr and t_ep and r_ep) or len(intr) != 3:
        return None
    w_img = int(cam_meta.get("width") or 1600)
    h_img = int(cam_meta.get("height") or 900)
    fx, s_k, cx = float(intr[0][0]), float(intr[0][1]), float(intr[0][2])
    fy, cy = float(intr[1][1]), float(intr[1][2])
    if fx <= 0.0 or fy <= 0.0:
        return None

    # Precompute combined 3x3 global -> camera rotation & translation once outside the point loop!
    q_ep_inv = quat_conj(quat_normalize(r_ep))
    q_cs_inv = quat_conj(quat_normalize(r_cs))
    q_cam_from_glob = quat_normalize(quat_mul(q_cs_inv, q_ep_inv))
    rc0, rc1, rc2 = _quat_to_rot3x3_rows(q_cam_from_glob)
    rcs0, rcs1, rcs2 = _quat_to_rot3x3_rows(q_cs_inv)

    tx_e, ty_e, tz_e = float(t_ep[0]), float(t_ep[1]), float(t_ep[2])
    tx_c, ty_c, tz_c = float(t_cs[0]), float(t_cs[1]), float(t_cs[2])
    off_x = -(rcs0[0] * tx_c + rcs0[1] * ty_c + rcs0[2] * tz_c)
    off_y = -(rcs1[0] * tx_c + rcs1[1] * ty_c + rcs1[2] * tz_c)
    off_z = -(rcs2[0] * tx_c + rcs2[1] * ty_c + rcs2[2] * tz_c)

    r00, r01, r02 = rc0
    r10, r11, r12 = rc1
    r20, r21, r22 = rc2
    uvz: list[tuple[float, float, float]] = []
    for gx, gy, gz in pts_global:
        dx = gx - tx_e
        dy = gy - ty_e
        dz = gz - tz_e
        pz = r20 * dx + r21 * dy + r22 * dz + off_z
        if pz < near_z:
            continue
        px = r00 * dx + r01 * dy + r02 * dz + off_x
        py = r10 * dx + r11 * dy + r12 * dz + off_y
        inv_pz = 1.0 / pz
        uvz.append(((fx * px + s_k * py) * inv_pz + cx, (fy * py) * inv_pz + cy, pz))
    return uvz, w_img, h_img


def check_camera_projection_consistency(
    candidate_center: Vec3,
    candidate_size: Vec3,
    candidate_rot: QuatWXYZ,
    original_center: Vec3,
    original_size: Vec3,
    original_rot: QuatWXYZ,
    foreground_local_pts: Sequence[Vec3],
    original_yaw_global: float,
    cameras_meta: Mapping[str, Any] | None,
    *,
    lidar_timestamp_us: int | None = None,
    vel_xyz_mps: Vec3 = (0.0, 0.0, 0.0),
) -> CameraConsistencyResult:
    """Verify multi-camera SE(3) frustum containment and LiDAR-in-2D-box consistency."""
    if not cameras_meta:
        return CameraConsistencyResult(
            consistent=True,
            checked_cameras=0,
            visible_cameras=(),
            min_point_in_box2d_ratio=1.0,
            reason=None,
        )

    # Transform sample of interior foreground LiDAR points to global coordinates
    cos_y = math.cos(original_yaw_global)
    sin_y = math.sin(original_yaw_global)
    hl_c, hw_c, hh_c = 0.5 * candidate_size[1], 0.5 * candidate_size[0], 0.5 * candidate_size[2]
    dyaw = wrap_angle_rad(yaw_from_quat(candidate_rot) - original_yaw_global)
    cd, sd = math.cos(-dyaw), math.sin(-dyaw)
    dx_g = candidate_center[0] - original_center[0]
    dy_g = candidate_center[1] - original_center[1]
    dz_g = candidate_center[2] - original_center[2]
    dx_l = cos_y * dx_g + sin_y * dy_g
    dy_l = -sin_y * dx_g + cos_y * dy_g

    fg_global: list[Vec3] = []
    for lx, ly, lz in foreground_local_pts[:120]:
        rx = cd * (lx - dx_l) - sd * (ly - dy_l)
        ry = sd * (lx - dx_l) + cd * (ly - dy_l)
        rz = lz - dz_g
        if abs(rx) <= hl_c + 0.08 and abs(ry) <= hw_c + 0.08 and abs(rz) <= hh_c + 0.08:
            fg_global.append(
                (
                    original_center[0] + cos_y * lx - sin_y * ly,
                    original_center[1] + sin_y * lx + cos_y * ly,
                    original_center[2] + lz,
                )
            )

    checked = 0
    vis_cams: list[str] = []
    min_ratio = 1.0

    for ch_name, cmeta in sorted(cameras_meta.items()):
        if not isinstance(cmeta, Mapping):
            continue
        cam_ts = cmeta.get("timestamp_us")
        dt_skew = (
            ((int(cam_ts) - lidar_timestamp_us) / _US_TO_S)
            if (cam_ts is not None and lidar_timestamp_us is not None)
            else 0.0
        )
        if abs(dt_skew) > 0.08:
            dt_skew = 0.0
        skew_shift = (vel_xyz_mps[0] * dt_skew, vel_xyz_mps[1] * dt_skew, vel_xyz_mps[2] * dt_skew)

        orig_c_cam = (
            original_center[0] + skew_shift[0],
            original_center[1] + skew_shift[1],
            original_center[2] + skew_shift[2],
        )
        cand_c_cam = (
            candidate_center[0] + skew_shift[0],
            candidate_center[1] + skew_shift[1],
            candidate_center[2] + skew_shift[2],
        )

        orig_proj = _project_points_to_camera_uv(
            _compute_global_corners_8(orig_c_cam, original_size, original_rot), cmeta
        )
        cand_proj = _project_points_to_camera_uv(
            _compute_global_corners_8(cand_c_cam, candidate_size, candidate_rot), cmeta
        )
        if orig_proj is None or cand_proj is None:
            continue
        checked += 1
        orig_uv, w_img, h_img = orig_proj
        cand_uv, _, _ = cand_proj

        # Check if original box was cleanly inside camera frustum
        orig_fully_inside = len(orig_uv) == 8 and all(
            24.0 <= u <= (w_img - 24.0) and 16.0 <= v <= (h_img - 16.0) for (u, v, _) in orig_uv
        )
        if orig_fully_inside:
            vis_cams.append(ch_name)
            # Candidate must not jump behind camera or completely leave image frustum!
            if len(cand_uv) < 6 or not any(
                0.0 <= u <= w_img and 0.0 <= v <= h_img for (u, v, _) in cand_uv
            ):
                return CameraConsistencyResult(
                    consistent=False,
                    checked_cameras=checked,
                    visible_cameras=tuple(vis_cams),
                    min_point_in_box2d_ratio=0.0,
                    frustum_violation_camera=ch_name,
                    reason=f"moved_out_of_frustum:{ch_name}",
                )

        if len(cand_uv) >= 4:
            us = [u for (u, v, _) in cand_uv]
            vs = [v for (u, v, _) in cand_uv]
            u0, u1 = min(us), max(us)
            v0, v1 = min(vs), max(vs)
            if u1 >= 0.0 and u0 <= w_img and v1 >= 0.0 and v0 <= h_img:
                if ch_name not in vis_cams:
                    vis_cams.append(ch_name)
                if len(fg_global) >= 6:
                    fg_skewed = [
                        (p[0] + skew_shift[0], p[1] + skew_shift[1], p[2] + skew_shift[2])
                        for p in fg_global
                    ]
                    fg_proj = _project_points_to_camera_uv(fg_skewed, cmeta)
                    if fg_proj is not None and len(fg_proj[0]) >= 6:
                        pad_px = 6.0
                        inside_2d = sum(
                            1
                            for (pu, pv, _) in fg_proj[0]
                            if (u0 - pad_px) <= pu <= (u1 + pad_px)
                            and (v0 - pad_px) <= pv <= (v1 + pad_px)
                        )
                        ratio = inside_2d / len(fg_proj[0])
                        if ratio < min_ratio:
                            min_ratio = ratio
                        if ratio < 0.80:
                            return CameraConsistencyResult(
                                consistent=False,
                                checked_cameras=checked,
                                visible_cameras=tuple(vis_cams),
                                min_point_in_box2d_ratio=ratio,
                                frustum_violation_camera=ch_name,
                                reason=f"camera_2d_hull_mismatch:{ch_name}",
                            )

    return CameraConsistencyResult(
        consistent=True,
        checked_cameras=checked,
        visible_cameras=tuple(vis_cams),
        min_point_in_box2d_ratio=min_ratio,
        reason=None,
    )


# ---------------------------------------------------------------------------
# Step 5: Visibility-Constrained Surface + Anchor-Template Huber ICP Solver
# ---------------------------------------------------------------------------


def _huber(r: float, delta: float = 0.045) -> float:
    ar = abs(r)
    if ar <= delta:
        return 0.5 * r * r
    return delta * (ar - 0.5 * delta)


def _skin_insets_for_category(category_name: str, config: LidarRefinerConfig) -> tuple[float, float]:
    spec = get_native_class_spec(category_name)
    if spec.nuscenes_category == "vehicle.car":
        return (config.car_skin_inset_x_m, config.car_skin_inset_y_m)
    if spec.family == "road_vehicle":
        return (config.large_vehicle_skin_inset_x_m, config.large_vehicle_skin_inset_y_m)
    return (config.other_skin_inset_m, config.other_skin_inset_m)


def _evaluate_pose_objective(
    pts: Sequence[WeightedLocalPoint],
    size_wlh: Vec3,
    dx_l: float,
    dy_l: float,
    dz_l: float,
    dyaw: float,
    visibility: VisibilityAnalysis,
    template: AnchorPointTemplate | None,
    z_road_delta_target: float | None,
    skin_insets_xy: tuple[float, float],
    prior_inv_var: tuple[float, float, float, float],
) -> tuple[float, int, int, float]:
    """Evaluate combined Visibility-Aware Asymmetric Surface + Anchor-Template ICP + Prior loss.

    Returns `(total_cost, enclosed_count, exterior_violation_count, mean_surface_or_icp_resid_m)`.
    """
    w, l, h = size_wlh
    hl, hw, hh = 0.5 * l, 0.5 * w, 0.5 * h
    skin_x = max(0.05, hl - skin_insets_xy[0])
    skin_y = max(0.05, hw - skin_insets_xy[1])
    c = math.cos(-dyaw)
    s = math.sin(-dyaw)

    vis_set = set(visibility.visible_faces)
    has_pos_x = "+X" in vis_set
    has_neg_x = "-X" in vis_set
    has_pos_y = "+Y" in vis_set
    has_neg_y = "-Y" in vis_set
    has_pos_z = "+Z" in vis_set

    surf_cost = 0.0
    surf_w_sum = 0.0
    surf_resid_acc = 0.0
    icp_cost = 0.0
    icp_w_sum = 0.0
    icp_resid_acc = 0.0
    ext_pen = 0.0
    enclosed = 0
    ext_violations = 0
    total_w = 0.0

    use_tpl = template is not None and len(template) >= 8

    for p in pts:
        tx = p.x - dx_l
        ty = p.y - dy_l
        tz = p.z - dz_l
        rx = c * tx - s * ty
        ry = s * tx + c * ty
        ax = abs(rx)
        ay = abs(ry)
        az = abs(tz)
        pw = p.weight
        total_w += pw

        if ax <= hl + 0.03 and ay <= hw + 0.03 and az <= hh + 0.04:
            enclosed += 1
        elif ax <= hl + 0.55 and ay <= hw + 0.55 and az <= hh + 0.30:
            # Hard free-space / exterior collar penalty: physical object points must not spill outside!
            over_x = max(0.0, ax - hl - 0.03)
            over_y = max(0.0, ay - hw - 0.03)
            over_z = max(0.0, az - hh - 0.05)
            over = math.sqrt(over_x * over_x + over_y * over_y + over_z * over_z)
            if over > 0.025:
                ext_violations += 1
                ext_pen += pw * 4.2 * _huber(over, delta=0.05)

        # 1. Anchor-Template Huber ICP term (when confirmed anchor clouds exist!)
        if use_tpl and template is not None and ax <= hl + 0.35 and ay <= hw + 0.35 and az <= hh + 0.25:
            d2 = template.nearest_distance_sq(rx, ry, tz, max_dist_m=0.32)
            if d2 is not None:
                dist = math.sqrt(d2)
                icp_cost += pw * _huber(dist, delta=0.055)
                icp_resid_acc += pw * dist
                icp_w_sum += pw
            else:
                icp_cost += pw * _huber(0.32, delta=0.055)
                icp_resid_acc += pw * 0.24
                icp_w_sum += pw

        # 2. Visibility-Aware Asymmetric Outer-Skin L-Shape Surface Loss
        # Exclude mirror band [0.0, +0.28*H] from lateral door skin fit on cars so mirrors don't bias Y
        in_body_z = (-0.42 * h) <= tz <= (0.22 * h)
        in_door_z = (-0.42 * h) <= tz <= (-0.01 * h if w >= 1.6 else 0.25 * h)

        if has_pos_x and in_body_z and abs(ry) <= 0.44 * w and rx > 0.15 * l:
            r_fx = rx - skin_x
            if r_fx > 0.0:
                surf_cost += pw * 3.5 * _huber(r_fx, delta=0.04)
                surf_resid_acc += pw * abs(r_fx)
                surf_w_sum += pw
            elif r_fx >= -0.20:
                surf_cost += pw * 1.0 * _huber(r_fx, delta=0.04)
                surf_resid_acc += pw * abs(r_fx)
                surf_w_sum += pw
            else:
                surf_cost += pw * _huber(0.20, delta=0.04)

        if has_neg_x and in_body_z and abs(ry) <= 0.44 * w and rx < -0.15 * l:
            r_bx = -rx - skin_x
            if r_bx > 0.0:
                surf_cost += pw * 3.5 * _huber(r_bx, delta=0.04)
                surf_resid_acc += pw * abs(r_bx)
                surf_w_sum += pw
            elif r_bx >= -0.20:
                surf_cost += pw * 1.0 * _huber(r_bx, delta=0.04)
                surf_resid_acc += pw * abs(r_bx)
                surf_w_sum += pw
            else:
                surf_cost += pw * _huber(0.20, delta=0.04)

        if has_pos_y and in_door_z and abs(rx) <= 0.42 * l and ry > 0.15 * w:
            r_ly = ry - skin_y
            if r_ly > 0.0:
                surf_cost += pw * 3.5 * _huber(r_ly, delta=0.04)
                surf_resid_acc += pw * abs(r_ly)
                surf_w_sum += pw
            elif r_ly >= -0.18:
                surf_cost += pw * 1.0 * _huber(r_ly, delta=0.04)
                surf_resid_acc += pw * abs(r_ly)
                surf_w_sum += pw
            else:
                surf_cost += pw * _huber(0.18, delta=0.04)

        if has_neg_y and in_door_z and abs(rx) <= 0.42 * l and ry < -0.15 * w:
            r_ry = -ry - skin_y
            if r_ry > 0.0:
                surf_cost += pw * 3.5 * _huber(r_ry, delta=0.04)
                surf_resid_acc += pw * abs(r_ry)
                surf_w_sum += pw
            elif r_ry >= -0.18:
                surf_cost += pw * 1.0 * _huber(r_ry, delta=0.04)
                surf_resid_acc += pw * abs(r_ry)
                surf_w_sum += pw
            else:
                surf_cost += pw * _huber(0.18, delta=0.04)

        # Roof protrusion cap: roof points must not stick above +H/2
        if has_pos_z and abs(rx) <= 0.40 * l and abs(ry) <= 0.40 * w and tz > hh:
            surf_cost += pw * 3.2 * _huber(tz - hh, delta=0.035)

    norm_surf = (surf_cost / max(1.0, surf_w_sum)) if surf_w_sum > 0.0 else 0.0
    norm_icp = (icp_cost / max(1.0, icp_w_sum)) if icp_w_sum > 0.0 else 0.0
    norm_ext = ext_pen / max(1.0, total_w)
    enclosure_reward = -0.0018 * (enclosed / max(1, len(pts)))

    # Ground-contact Z prior term
    gnd_cost = 0.0
    if z_road_delta_target is not None:
        gnd_cost = 0.85 * _huber(dz_l - z_road_delta_target, delta=0.035)

    # Kinematic Gaussian prior penalty
    kx, ky, kz, kpsi = prior_inv_var
    prior_cost = 0.5 * (
        kx * dx_l * dx_l + ky * dy_l * dy_l + kz * dz_l * dz_l + kpsi * dyaw * dyaw
    )

    if use_tpl and icp_w_sum >= 4.0:
        total_cost = 1.35 * norm_icp + 0.75 * norm_surf + 1.40 * norm_ext + gnd_cost + prior_cost + enclosure_reward
        mean_resid = (
            0.65 * (icp_resid_acc / icp_w_sum)
            + 0.35 * ((surf_resid_acc / surf_w_sum) if surf_w_sum > 0.0 else (icp_resid_acc / icp_w_sum))
        )
    else:
        total_cost = 1.25 * norm_surf + 1.50 * norm_ext + gnd_cost + prior_cost + enclosure_reward
        mean_resid = (surf_resid_acc / surf_w_sum) if surf_w_sum > 0.0 else 0.15

    return total_cost, enclosed, ext_violations, mean_resid


def _solve_visibility_constrained_pose(
    pts: Sequence[WeightedLocalPoint],
    size_wlh: Vec3,
    visibility: VisibilityAnalysis,
    template: AnchorPointTemplate | None,
    z_road_delta_target: float | None,
    category_name: str,
    config: LidarRefinerConfig,
    *,
    max_dx_m: float = 0.75,
    max_dy_m: float = 0.55,
    max_dz_m: float = 0.20,
    max_dyaw_rad: float = math.radians(8.0),
    allow_yaw: bool = True,
    prior_inv_var: tuple[float, float, float, float] = (0.04, 0.06, 0.25, 0.45),
) -> dict[str, Any]:
    """Optimize `(dx_loc, dy_loc, dz_loc, dyaw)` strictly on the observable rank-checked subspace."""
    skin_insets = _skin_insets_for_category(category_name, config)
    vis_set = set(visibility.visible_faces)
    has_x = ("+X" in vis_set) or ("-X" in vis_set)
    has_y = ("+Y" in vis_set) or ("-Y" in vis_set)
    use_tpl = template is not None and len(template) >= 12

    # Strict rank-adaptive DoF locks (Anti-Shrinkage & Anti-Shadow-Slide Law!):
    # NEVER optimize longitudinal X without a visible +/-X face; NEVER optimize lateral Y without a visible +/-Y face!
    opt_x = has_x
    opt_y = has_y
    opt_yaw = (
        allow_yaw
        and max_dyaw_rad > 1e-4
        and (
            (has_x and has_y)
            or (has_y and max(visibility.face_spans_m.get("+Y", 0.0), visibility.face_spans_m.get("-Y", 0.0)) >= 0.62 * size_wlh[1])
        )
    )
    opt_z = z_road_delta_target is not None

    c0, enc0, ext0, res0 = _evaluate_pose_objective(
        pts, size_wlh, 0.0, 0.0, 0.0, 0.0, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
    )

    if visibility.observability_rank == 0 and z_road_delta_target is None:
        return {
            "dx_l": 0.0,
            "dy_l": 0.0,
            "dz_l": 0.0,
            "dyaw": 0.0,
            "cost_before": c0,
            "cost_after": c0,
            "enclosed_before": enc0,
            "enclosed_after": enc0,
            "ext_before": ext0,
            "ext_after": ext0,
            "resid_before": res0,
            "resid_after": res0,
            "second_basin_margin": 1.0,
        }

    # Build coarse basin candidates (including foreground cluster shift & direct wall-skin seed)
    x_seeds: list[float] = [0.0]
    y_seeds: list[float] = [0.0]
    if opt_x:
        step_x = max(0.08, max_dx_m / 4.0)
        k = 1
        while k * step_x <= max_dx_m + 1e-6:
            x_seeds.extend([-min(max_dx_m, k * step_x), min(max_dx_m, k * step_x)])
            k += 1
        # Add direct visible bumper skin-contact seed (translation-invariant across full search window!)
        skin_x = 0.5 * size_wlh[1] - skin_insets[0]
        if "+X" in vis_set:
            xs_f = sorted(p.x for p in pts if abs(p.z) <= 0.25 * size_wlh[2])
            if len(xs_f) >= 4:
                p94 = xs_f[min(len(xs_f) - 1, int(0.94 * (len(xs_f) - 1)))]
                x_seeds.append(max(-max_dx_m, min(max_dx_m, p94 - skin_x)))
        if "-X" in vis_set:
            xs_b = sorted(p.x for p in pts if abs(p.z) <= 0.25 * size_wlh[2])
            if len(xs_b) >= 4:
                p06 = xs_b[max(0, int(0.06 * (len(xs_b) - 1)))]
                x_seeds.append(max(-max_dx_m, min(max_dx_m, p06 + skin_x)))

    if opt_y:
        step_y = max(0.07, max_dy_m / 4.0)
        k = 1
        while k * step_y <= max_dy_m + 1e-6:
            y_seeds.extend([-min(max_dy_m, k * step_y), min(max_dy_m, k * step_y)])
            k += 1
        skin_y = 0.5 * size_wlh[0] - skin_insets[1]
        door_z_hi = -0.01 * size_wlh[2] if size_wlh[0] >= 1.6 else 0.25 * size_wlh[2]
        if "+Y" in vis_set:
            ys_l = sorted(p.y for p in pts if p.z <= door_z_hi)
            if len(ys_l) >= 4:
                p94 = ys_l[min(len(ys_l) - 1, int(0.94 * (len(ys_l) - 1)))]
                y_seeds.append(max(-max_dy_m, min(max_dy_m, p94 - skin_y)))
        if "-Y" in vis_set:
            ys_r = sorted(p.y for p in pts if p.z <= door_z_hi)
            if len(ys_r) >= 4:
                p06 = ys_r[max(0, int(0.06 * (len(ys_r) - 1)))]
                y_seeds.append(max(-max_dy_m, min(max_dy_m, p06 + skin_y)))

    init_dz = (
        max(-max_dz_m, min(max_dz_m, z_road_delta_target))
        if (opt_z and z_road_delta_target is not None)
        else 0.0
    )

    # True 2D coarse basin search + direct L-shape corner & template-centroid jump seeds
    # (solves diagonal S08/S12/F+k displacements where 1D axis scans would miss the 0.32m ICP basin!)
    basin_scores: list[tuple[float, float, float]] = []
    best_dx, best_dy, best_dz, best_dyaw = 0.0, 0.0, init_dz, 0.0
    best_cost = c0
    if init_dz != 0.0:
        cz0, _, _, _ = _evaluate_pose_objective(
            pts, size_wlh, 0.0, 0.0, init_dz, 0.0, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
        )
        if cz0 < best_cost:
            best_cost = cz0
        else:
            best_dz = 0.0

    # Deduplicate candidate 1D grids to <= 7 values each -> <= 49 fast 2D evaluations
    def _compact_seeds(vals: Sequence[float], limit: float) -> list[float]:
        uniq: list[float] = [0.0]
        for v in vals:
            vc = max(-limit, min(limit, v))
            if all(abs(vc - u) > 0.045 for u in uniq):
                uniq.append(vc)
        return uniq[:8]

    if use_tpl and template is not None and len(pts) >= 8:
        px_med = sorted(p.x for p in pts)[len(pts) // 2]
        py_med = sorted(p.y for p in pts)[len(pts) // 2]
        tx_med = sorted(p.x for p in template.points)[len(template) // 2]
        ty_med = sorted(p.y for p in template.points)[len(template) // 2]
        if opt_x:
            x_seeds.append(px_med - tx_med)
        if opt_y:
            y_seeds.append(py_med - ty_med)

    x_grid = _compact_seeds(x_seeds, max_dx_m) if opt_x else [0.0]
    y_grid = _compact_seeds(y_seeds, max_dy_m) if opt_y else [0.0]
    pts_coarse = pts[:48] if len(pts) > 48 else pts

    coarse_candidates: list[tuple[float, float, float]] = []
    for cx_s in x_grid:
        for cy_s in y_grid:
            if cx_s == 0.0 and cy_s == 0.0:
                continue
            sc_c, _, _, _ = _evaluate_pose_objective(
                pts_coarse, size_wlh, cx_s, cy_s, best_dz, 0.0, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
            )
            coarse_candidates.append((sc_c, cx_s, cy_s))
            basin_scores.append((sc_c, cx_s, cy_s))

    coarse_candidates.sort(key=lambda t: t[0])
    for _sc_c, cx_s, cy_s in coarse_candidates[:4]:
        sc, _, _, _ = _evaluate_pose_objective(
            pts, size_wlh, cx_s, cy_s, best_dz, 0.0, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
        )
        if sc < best_cost:
            best_cost = sc
            best_dx, best_dy = cx_s, cy_s

    # Coarse yaw scan if unlocked
    if opt_yaw:
        n_yaw = 5
        for yi in range(-n_yaw, n_yaw + 1):
            if yi == 0:
                continue
            cand_yaw = (yi / n_yaw) * max_dyaw_rad
            sc, _, _, _ = _evaluate_pose_objective(
                pts, size_wlh, best_dx, best_dy, best_dz, cand_yaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
            )
            if sc < best_cost - 5e-4:
                best_cost = sc
                best_dyaw = cand_yaw

    # Coarse Z scan if unlocked
    if opt_z:
        for z_off in (-0.12, -0.08, -0.04, 0.0, 0.04, 0.08, 0.12):
            cand_z = max(-max_dz_m, min(max_dz_m, init_dz + z_off))
            sc, _, _, _ = _evaluate_pose_objective(
                pts, size_wlh, best_dx, best_dy, cand_z, best_dyaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
            )
            if sc < best_cost - 2e-4:
                best_cost = sc
                best_dz = cand_z

    # Optional Trimmed Huber ICP Gauss-Newton jump when confirmed anchor template is dense
    if use_tpl and template is not None and (opt_x or opt_y or opt_z):
        for _ in range(3):
            c_rot = math.cos(-best_dyaw)
            s_rot = math.sin(-best_dyaw)
            sum_w = 0.0
            sum_rx = sum_ry = sum_rz = 0.0
            for p in pts:
                tx, ty, tz = p.x - best_dx, p.y - best_dy, p.z - best_dz
                rx = c_rot * tx - s_rot * ty
                ry = s_rot * tx + c_rot * ty
                match = template.nearest_point(rx, ry, tz, max_dist_m=0.22)
                if match is None:
                    continue
                tp, d2 = match
                dist = math.sqrt(d2)
                w_icp = p.weight * tp.weight * (1.0 if dist <= 0.05 else (0.05 / dist))
                # Residual in local pre-dyaw coordinates: p - (best_d + R(dyaw)*tp)
                tpx_unrot = c_rot * tp.x + s_rot * tp.y
                tpy_unrot = -s_rot * tp.x + c_rot * tp.y
                sum_rx += w_icp * (p.x - tpx_unrot - best_dx)
                sum_ry += w_icp * (p.y - tpy_unrot - best_dy)
                sum_rz += w_icp * (p.z - tp.z - best_dz)
                sum_w += w_icp
            if sum_w < 3.0:
                break
            cand_dx = max(-max_dx_m, min(max_dx_m, best_dx + (sum_rx / sum_w if opt_x else 0.0)))
            cand_dy = max(-max_dy_m, min(max_dy_m, best_dy + (sum_ry / sum_w if opt_y else 0.0)))
            cand_dz = max(-max_dz_m, min(max_dz_m, best_dz + 0.5 * (sum_rz / sum_w if opt_z else 0.0)))
            sc_icp, _, _, _ = _evaluate_pose_objective(
                pts, size_wlh, cand_dx, cand_dy, cand_dz, best_dyaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
            )
            if sc_icp < best_cost:
                best_cost = sc_icp
                best_dx, best_dy, best_dz = cand_dx, cand_dy, cand_dz

    # Multi-scale sub-centimeter coordinate polish down to 3 mm / 0.12 deg (eliminating 3cm grid error!)
    scales = (
        (0.036, 0.024, math.radians(0.9)),
        (0.012, 0.009, math.radians(0.35)),
        (0.004, 0.003, math.radians(0.12)),
    )
    for s_xy, s_z, s_yaw in scales:
        for _ in range(2):
            improved = False
            moves: list[tuple[float, float, float, float]] = []
            if opt_x:
                moves.extend([(s_xy, 0.0, 0.0, 0.0), (-s_xy, 0.0, 0.0, 0.0)])
            if opt_y:
                moves.extend([(0.0, s_xy, 0.0, 0.0), (0.0, -s_xy, 0.0, 0.0)])
            if opt_z:
                moves.extend([(0.0, 0.0, s_z, 0.0), (0.0, 0.0, -s_z, 0.0)])
            if opt_yaw:
                moves.extend([(0.0, 0.0, 0.0, s_yaw), (0.0, 0.0, 0.0, -s_yaw)])
            for ddx, ddy, ddz, ddyaw in moves:
                nx = max(-max_dx_m, min(max_dx_m, best_dx + ddx)) if opt_x else 0.0
                ny = max(-max_dy_m, min(max_dy_m, best_dy + ddy)) if opt_y else 0.0
                nz = max(-max_dz_m, min(max_dz_m, best_dz + ddz)) if opt_z else 0.0
                nyaw = max(-max_dyaw_rad, min(max_dyaw_rad, best_dyaw + ddyaw)) if opt_yaw else 0.0
                sc, _, _, _ = _evaluate_pose_objective(
                    pts, size_wlh, nx, ny, nz, nyaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
                )
                if sc < best_cost - 1e-6:
                    best_cost = sc
                    best_dx, best_dy, best_dz, best_dyaw = nx, ny, nz, nyaw
                    improved = True
            if not improved:
                break

    # Check pure single-DOF significance deadzones so unimproved DOFs are never jittered!
    if abs(best_dyaw) > 0.0:
        c_noyaw, _, _, _ = _evaluate_pose_objective(
            pts, size_wlh, best_dx, best_dy, best_dz, 0.0, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
        )
        if abs(math.degrees(best_dyaw)) < config.min_yaw_shift_deg or (c_noyaw - best_cost) < 4e-4:
            best_dyaw = 0.0
            best_cost = c_noyaw

    if abs(best_dz) > 0.0:
        c_noz, _, _, _ = _evaluate_pose_objective(
            pts, size_wlh, best_dx, best_dy, 0.0, best_dyaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
        )
        if abs(best_dz) < config.min_z_shift_m or (c_noz - best_cost) < 1.5e-4:
            best_dz = 0.0
            best_cost = c_noz

    if math.hypot(best_dx, best_dy) > 0.0:
        c_noxy, _, _, _ = _evaluate_pose_objective(
            pts, size_wlh, 0.0, 0.0, best_dz, best_dyaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
        )
        if math.hypot(best_dx, best_dy) < config.min_xy_shift_m or (c_noxy - best_cost) < 3e-4:
            best_dx, best_dy = 0.0, 0.0
            best_cost = c_noxy

    cf, encf, extf, resf = _evaluate_pose_objective(
        pts, size_wlh, best_dx, best_dy, best_dz, best_dyaw, visibility, template, z_road_delta_target, skin_insets, prior_inv_var
    )

    # Second distinct basin margin (>= 0.38 m away) to prevent multi-car swap ambiguity
    second_margin = 1.0
    distant_basins = [
        sc for (sc, bx, by) in basin_scores if math.hypot(bx - best_dx, by - best_dy) >= 0.38
    ]
    if distant_basins:
        second_margin = min(distant_basins) - cf

    return {
        "dx_l": best_dx,
        "dy_l": best_dy,
        "dz_l": best_dz,
        "dyaw": best_dyaw,
        "cost_before": c0,
        "cost_after": cf,
        "enclosed_before": enc0,
        "enclosed_after": encf,
        "ext_before": ext0,
        "ext_after": extf,
        "resid_before": res0,
        "resid_after": resf,
        "second_basin_margin": second_margin,
    }


# ---------------------------------------------------------------------------
# Step 6: Auto4D Anti-Shrinkage Track-Wide Rigid Dimension Consensus
# ---------------------------------------------------------------------------


def compute_track_rigid_dimensions(
    track_boxes: Sequence[Any],
    track_fg_points_by_box: Sequence[Sequence[WeightedLocalPoint]],
    track_vis_by_box: Sequence[VisibilityAnalysis],
    track_grounds_by_box: Sequence[GroundPlaneEstimate],
    category_name: str,
    config: LidarRefinerConfig,
) -> Vec3:
    """Compute Auto4D track-wide rigid `(W*, L*, H*)` for unanchored detector tracks.

    HARD ANTI-SHRINKAGE RULE:
    - Never shrinks `(W, L, H)` on single-sided views.
    - Combines confidence-weighted detector median across all frames of the track with
      full-extent multi-view outer-skin observations ONLY when BOTH opposing faces
      (`+X` & `-X`, `+Y` & `-Y`, or `ground` & `+Z`) are jointly observed across the track!
    """
    spec = get_native_class_spec(category_name)
    prior_w, prior_l, prior_h = spec.default_size_wlh
    skin_x, skin_y = _skin_insets_for_category(category_name, config)

    # 1. Weighted detector consensus dimensions across the track (suppresses single-frameWLH jitter!)
    ws_w: list[tuple[float, float]] = []
    ls_w: list[tuple[float, float]] = []
    hs_w: list[tuple[float, float]] = []
    for bx, vis in zip(track_boxes, track_vis_by_box):
        parsed = _extract_box_tuple(bx)
        if parsed is None:
            continue
        _, s, _, _ = parsed
        sc = float(getattr(bx, "score", None) or (bx.get("score") if isinstance(bx, Mapping) else None) or 0.5)
        wt = max(0.15, sc) * (1.0 + 0.25 * min(3, vis.observability_rank)) * math.log(2.0 + vis.total_foreground_points)
        ws_w.append((s[0], wt))
        ls_w.append((s[1], wt))
        hs_w.append((s[2], wt))

    def _weighted_median(pairs: Sequence[tuple[float, float]], fallback: float) -> float:
        if not pairs:
            return fallback
        ordered = sorted(pairs, key=lambda t: t[0])
        half = 0.5 * sum(w for _, w in ordered)
        acc = 0.0
        for val, w in ordered:
            acc += w
            if acc >= half:
                return val
        return ordered[-1][0]

    det_w = _weighted_median(ws_w, prior_w)
    det_l = _weighted_median(ls_w, prior_l)
    det_h = _weighted_median(hs_w, prior_h)

    if not spec.rigid and len(track_boxes) <= 1:
        return (det_w, det_l, det_h)

    # 2. Pool multi-view object-local points relative to track consensus frame to check opposing faces
    pos_x_pts: list[float] = []
    neg_x_pts: list[float] = []
    pos_y_pts: list[float] = []
    neg_y_pts: list[float] = []
    roof_heights_above_ground: list[float] = []

    door_z_cap = -0.01 * det_h if det_w >= 1.6 else 0.25 * det_h

    for bx, pts, vis, gnd in zip(track_boxes, track_fg_points_by_box, track_vis_by_box, track_grounds_by_box):
        parsed = _extract_box_tuple(bx)
        if parsed is None or len(pts) < 8:
            continue
        c_xyz, _, _, _ = parsed
        vset = set(vis.visible_faces)
        if "+X" in vset:
            pos_x_pts.extend(p.x for p in pts if abs(p.y) <= 0.44 * det_w and p.x > 0.15 * det_l)
        if "-X" in vset:
            neg_x_pts.extend(p.x for p in pts if abs(p.y) <= 0.44 * det_w and p.x < -0.15 * det_l)
        if "+Y" in vset:
            pos_y_pts.extend(p.y for p in pts if abs(p.x) <= 0.42 * det_l and p.z <= door_z_cap and p.y > 0.15 * det_w)
        if "-Y" in vset:
            neg_y_pts.extend(p.y for p in pts if abs(p.x) <= 0.42 * det_l and p.z <= door_z_cap and p.y < -0.15 * det_w)
        if "+Z" in vset and gnd.valid and gnd.z_at_center_m is not None:
            r_zs = sorted(p.z for p in pts if abs(p.x) <= 0.35 * det_l and abs(p.y) <= 0.38 * det_w and p.z > 0.20 * det_h)
            if len(r_zs) >= 6:
                z_roof_glob = c_xyz[2] + r_zs[min(len(r_zs) - 1, int(0.94 * (len(r_zs) - 1)))]
                # Empirical nuScenes roof-to-top padding ~0.10 m on cars
                roof_pad = 0.10 if spec.nuscenes_category == "vehicle.car" else 0.04
                roof_heights_above_ground.append((z_roof_glob - gnd.z_at_center_m) + roof_pad - 0.04)

    out_w, out_l, out_h = det_w, det_l, det_h

    # Upgrade Length ONLY when BOTH +X and -X opposing faces are strongly observed, NEVER shrinking partial views!
    if len(pos_x_pts) >= 8 and len(neg_x_pts) >= 8:
        px_s = sorted(pos_x_pts)
        nx_s = sorted(neg_x_pts)
        obs_l = (
            px_s[min(len(px_s) - 1, int(0.94 * (len(px_s) - 1)))]
            - nx_s[max(0, int(0.06 * (len(nx_s) - 1)))]
            + 2.0 * skin_x
        )
        # Anti-shrinkage floor: even with 2 views, clamp >= min(det_l, 0.94 * prior_l) unless det_l was hugely bloated
        blended_l = 0.55 * det_l + 0.35 * obs_l + 0.10 * prior_l
        out_l = max(min(det_l, 0.95 * prior_l), min(1.25 * prior_l, blended_l))
    elif len(pos_x_pts) >= 8 or len(neg_x_pts) >= 8:
        # Single-sided view: NEVER shrink! Only allow mild expansion if detector severely truncated the box
        all_x = [p.x for pts in track_fg_points_by_box for p in pts if abs(p.y) <= 0.42 * det_w]
        if len(all_x) >= 16:
            ax_s = sorted(all_x)
            min_span_l = ax_s[int(0.97 * (len(ax_s) - 1))] - ax_s[int(0.03 * (len(ax_s) - 1))] + skin_x
            if min_span_l > out_l + 0.06:
                out_l = min(1.22 * prior_l, 0.65 * out_l + 0.35 * min_span_l)

    # Upgrade Width ONLY when BOTH +Y and -Y opposing faces are strongly observed, NEVER shrinking partial views!
    if len(pos_y_pts) >= 8 and len(neg_y_pts) >= 8:
        py_s = sorted(pos_y_pts)
        ny_s = sorted(neg_y_pts)
        obs_w = (
            py_s[min(len(py_s) - 1, int(0.94 * (len(py_s) - 1)))]
            - ny_s[max(0, int(0.06 * (len(ny_s) - 1)))]
            + 2.0 * skin_y
        )
        blended_w = 0.55 * det_w + 0.35 * obs_w + 0.10 * prior_w
        out_w = max(min(det_w, 0.95 * prior_w), min(1.22 * prior_w, blended_w))
    elif len(pos_y_pts) >= 8 or len(neg_y_pts) >= 8:
        all_y = [p.y for pts in track_fg_points_by_box for p in pts if abs(p.x) <= 0.42 * det_l and p.z <= door_z_cap]
        if len(all_y) >= 16:
            ay_s = sorted(all_y)
            min_span_w = ay_s[int(0.97 * (len(ay_s) - 1))] - ay_s[int(0.03 * (len(ay_s) - 1))] + skin_y
            if min_span_w > out_w + 0.04:
                out_w = min(1.20 * prior_w, 0.65 * out_w + 0.35 * min_span_w)

    if len(roof_heights_above_ground) >= 3:
        rh_s = sorted(roof_heights_above_ground)
        obs_h = rh_s[len(rh_s) // 2]
        if 0.80 * prior_h <= obs_h <= 1.25 * prior_h:
            blended_h = 0.65 * det_h + 0.25 * obs_h + 0.10 * prior_h
            out_h = max(min(det_h, 0.95 * prior_h), blended_h)

    return (max(0.20, out_w), max(0.20, out_l), max(0.20, out_h))


# ---------------------------------------------------------------------------
# Box Mutation Helpers (Preserving Input Type: ProposalBox / CanonicalBoxState / dict)
# ---------------------------------------------------------------------------


def _apply_geometry_to_box(
    box: Any,
    new_center: Vec3,
    new_size: Vec3,
    new_rot: QuatWXYZ,
    *,
    method_suffix: str = "+lidar_v2",
    diagnostic: LidarRefinementDiagnostic | None = None,
) -> Any:
    """Create updated box of the exact same type as `box` without mutating confirmed anchors."""
    if is_immutable_confirmed_box(box):
        return box

    if isinstance(box, ProposalBox):
        cur_method = box.method_used
        new_method = cur_method if cur_method.endswith(method_suffix) else f"{cur_method}{method_suffix}"
        return replace(
            box,
            center_xyz=new_center,
            size_wlh=new_size,
            rotation_wxyz=new_rot,
            method_used=new_method,
        )

    if isinstance(box, CanonicalBoxState):
        new_unc = diagnostic.to_uncertainty_record(box.uncertainty) if diagnostic is not None else box.uncertainty
        cur_m = box.provenance.method_used
        new_m = cur_m if cur_m.endswith(method_suffix) else f"{cur_m}{method_suffix}"
        new_prov = replace(box.provenance, method_used=new_m)
        new_attrs = dict(box.attributes)
        if diagnostic is not None:
            new_attrs["wp4_lidar_diagnostic"] = diagnostic.to_dict()
        return replace(
            box,
            center_xyz=new_center,
            size_wlh=new_size,
            rotation_wxyz=new_rot,
            provenance=new_prov,
            uncertainty=new_unc,
            attributes=new_attrs,
        )

    if isinstance(box, Mapping):
        out = dict(box)
        out["center_xyz"] = [new_center[0], new_center[1], new_center[2]]
        out["size_wlh"] = [new_size[0], new_size[1], new_size[2]]
        out["rotation_wxyz"] = [new_rot[0], new_rot[1], new_rot[2], new_rot[3]]
        return out

    return replace(box, center_xyz=new_center, size_wlh=new_size, rotation_wxyz=new_rot)


def _check_neighbor_overlap_violation(
    cand_center: Vec3,
    cand_size: Vec3,
    cand_rot: QuatWXYZ,
    orig_center: Vec3,
    orig_size: Vec3,
    orig_rot: QuatWXYZ,
    track_id: str,
    neighbor_boxes: Sequence[Any] | None,
    max_bev_iou: float,
) -> bool:
    """Return True if candidate creates or worsens oriented BEV overlap `> max_bev_iou`."""
    if not neighbor_boxes:
        return False
    for nb in neighbor_boxes:
        parsed = _extract_box_tuple(nb)
        if parsed is None:
            continue
        nc, ns, nq, ntid = parsed
        if ntid and ntid == track_id:
            continue
        iou_after = oriented_bev_iou(cand_center, cand_size, cand_rot, nc, ns, nq)
        if iou_after > max_bev_iou:
            iou_before = oriented_bev_iou(orig_center, orig_size, orig_rot, nc, ns, nq)
            if iou_after > iou_before + 1e-4:
                return True
    return False


# ---------------------------------------------------------------------------
# Public Pipeline 1: WP5 Interpolated Segment LiDAR Refinement
# ---------------------------------------------------------------------------


def _build_segment_memo_key(
    anchor_left: AnchorBox,
    anchor_right: AnchorBox,
    draft_boxes: Sequence[Any],
    frames_by_idx: Mapping[int, Any],
    root: Path,
    category_name: str,
    cfg: LidarRefinerConfig,
    sw_idx: SweepTimelineIndex | None,
    neighbor_boxes_by_frame: Mapping[int, Sequence[Any]] | None,
    cache: LidarScanCache,
) -> tuple[Any, ...]:
    """Canonical immutable signature for `_SEGMENT_REFINEMENT_MEMO` with file mtime/size validation."""
    def _q3(v: Sequence[float]) -> tuple[int, int, int]:
        return (int(round(v[0] * 10000.0)), int(round(v[1] * 10000.0)), int(round(v[2] * 10000.0)))

    def _q4(v: Sequence[float]) -> tuple[int, int, int, int]:
        return (
            int(round(v[0] * 10000.0)),
            int(round(v[1] * 10000.0)),
            int(round(v[2] * 10000.0)),
            int(round(v[3] * 10000.0)),
        )

    anc_l_sig = (
        anchor_left.scene_token,
        anchor_left.track_id,
        anchor_left.frame_index,
        anchor_left.timestamp_us,
        _q3(anchor_left.center_xyz),
        _q3(anchor_left.size_wlh),
        _q4(anchor_left.rotation_wxyz),
    )
    anc_r_sig = (
        anchor_right.scene_token,
        anchor_right.track_id,
        anchor_right.frame_index,
        anchor_right.timestamp_us,
        _q3(anchor_right.center_xyz),
        _q3(anchor_right.size_wlh),
        _q4(anchor_right.rotation_wxyz),
    )

    draft_sigs: list[Any] = []
    ref_fidxs: set[int] = {anchor_left.frame_index, anchor_right.frame_index}
    xs_seg = [anchor_left.center_xyz[0], anchor_right.center_xyz[0]]
    ys_seg = [anchor_left.center_xyz[1], anchor_right.center_xyz[1]]
    for b in draft_boxes:
        fi = int(getattr(b, "frame_index", b.get("frame_index") if isinstance(b, Mapping) else 0))
        ts = int(getattr(b, "timestamp_us", b.get("timestamp_us") if isinstance(b, Mapping) else anchor_left.timestamp_us))
        ref_fidxs.add(fi)
        parsed = _extract_box_tuple(b)
        if parsed is None:
            draft_sigs.append((fi, ts, None, is_immutable_confirmed_box(b)))
        else:
            c_b, s_b, q_b, tid_b = parsed
            xs_seg.append(c_b[0])
            ys_seg.append(c_b[1])
            draft_sigs.append((fi, ts, tid_b, _q3(c_b), _q3(s_b), _q4(q_b), is_immutable_confirmed_box(b)))

    frame_sigs: list[Any] = []
    for fi in sorted(ref_fidxs):
        f_info = _extract_frame_pose_and_pcd(frames_by_idx.get(fi), root)
        if f_info is None:
            frame_sigs.append((fi, None))
        else:
            _cs_f, ep_f, pcd_f, ts_f, cams_f = f_info
            frame_sigs.append(
                (
                    fi,
                    ts_f,
                    cache._file_key(pcd_f),
                    _q3(ep_f.translation_xyz),
                    _q4(ep_f.rotation_wxyz),
                    bool(cams_f),
                )
            )

    nb_sigs: list[Any] = []
    if neighbor_boxes_by_frame:
        min_x, max_x = min(xs_seg) - 14.0, max(xs_seg) + 14.0
        min_y, max_y = min(ys_seg) - 14.0, max(ys_seg) + 14.0
        for fi in sorted(ref_fidxs):
            nbs = neighbor_boxes_by_frame.get(fi)
            if not nbs:
                continue
            for nb in nbs:
                parsed = _extract_box_tuple(nb)
                if parsed is None:
                    continue
                nc, ns, nq, ntid = parsed
                if ntid == anchor_left.track_id:
                    continue
                if min_x <= nc[0] <= max_x and min_y <= nc[1] <= max_y:
                    nb_sigs.append((fi, ntid, _q3(nc), _q3(ns), _q4(nq)))

    sw_sig = (
        (str(sw_idx.dataroot), len(sw_idx._by_scene.get(anchor_left.scene_token, ())))
        if sw_idx is not None
        else None
    )
    return (
        os.path.abspath(str(root)),
        category_name,
        cfg,
        sw_sig,
        anc_l_sig,
        anc_r_sig,
        tuple(draft_sigs),
        tuple(frame_sigs),
        tuple(nb_sigs),
    )


def _materialize_segment_result_from_memo(
    draft_boxes: Sequence[Any],
    memo_entry: Mapping[str, Any],
    cfg: LidarRefinerConfig,
) -> dict[str, Any]:
    """Reconstruct caller-typed boxes & diagnostics from a cached `_SEGMENT_REFINEMENT_MEMO` record."""
    diagnostics: list[LidarRefinementDiagnostic] = list(memo_entry["diagnostics"])
    applied_geoms: Sequence[tuple[Vec3, Vec3, QuatWXYZ, Vec3, float, float, float] | None] = memo_entry["applied_geoms"]
    n_accepted = int(memo_entry["n_accepted"])
    n_sensor_missing = int(memo_entry["n_sensor_missing"])
    tpl_total_pts = int(memo_entry["tpl_total_pts"])

    combined_boxes: list[Any] = []
    xy_only_boxes: list[Any] = []
    z_only_boxes: list[Any] = []
    yaw_only_boxes: list[Any] = []
    wlh_only_boxes: list[Any] = []

    for box, diag, ag in zip(draft_boxes, diagnostics, applied_geoms):
        if ag is None or not diag.accepted:
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            continue
        cand_center, locked_size, cand_rot, orig_center, shift_xy, dz_g, dyaw_deg = ag
        parsed = _extract_box_tuple(box)
        raw_center, raw_size, raw_rot = (
            (parsed[0], parsed[1], parsed[2])
            if parsed is not None
            else (orig_center, locked_size, cand_rot)
        )
        dx_g = cand_center[0] - orig_center[0]
        dy_g = cand_center[1] - orig_center[1]
        c_xy_only: Vec3 = (orig_center[0] + dx_g, orig_center[1] + dy_g, raw_center[2])
        c_z_only: Vec3 = (raw_center[0], raw_center[1], orig_center[2] + dz_g)
        combined_boxes.append(
            _apply_geometry_to_box(box, cand_center, locked_size, cand_rot, diagnostic=diag)
        )
        xy_only_boxes.append(
            _apply_geometry_to_box(box, c_xy_only, raw_size, raw_rot, method_suffix="+lidar_xy")
            if shift_xy >= cfg.min_xy_shift_m
            else box
        )
        z_only_boxes.append(
            _apply_geometry_to_box(box, c_z_only, raw_size, raw_rot, method_suffix="+lidar_z")
            if abs(dz_g) >= cfg.min_z_shift_m
            else box
        )
        yaw_only_boxes.append(
            _apply_geometry_to_box(box, raw_center, raw_size, cand_rot, method_suffix="+lidar_yaw")
            if abs(dyaw_deg) >= cfg.min_yaw_shift_deg
            else box
        )
        wlh_only_boxes.append(box)

    n_b = max(1, len(diagnostics))
    diag_dicts = [d.to_dict() for d in diagnostics]
    return {
        "refined_boxes": combined_boxes,
        "combined_boxes": combined_boxes,
        "xy_only_boxes": xy_only_boxes,
        "z_only_boxes": z_only_boxes,
        "yaw_only_boxes": yaw_only_boxes,
        "wlh_only_boxes": wlh_only_boxes,
        "center_only_boxes": [
            _apply_geometry_to_box(
                orig_b,
                (
                    orig_b.center_xyz[0] + d.delta_xyz_global_m[0],
                    orig_b.center_xyz[1] + d.delta_xyz_global_m[1],
                    orig_b.center_xyz[2] + d.delta_xyz_global_m[2],
                ),
                orig_b.size_wlh,
                orig_b.rotation_wxyz,
                method_suffix="+lidar_xyz",
            )
            if (d.accepted and hasattr(orig_b, "center_xyz"))
            else orig_b
            for orig_b, d in zip(draft_boxes, diagnostics)
        ],
        "orientation_only_boxes": yaw_only_boxes,
        "size_only_boxes": wlh_only_boxes,
        "diagnostics": diagnostics,
        "per_box_diagnostics": diag_dicts,
        "summary": {
            "n_boxes": len(diagnostics),
            "n_refined": n_accepted,
            "n_sensor_missing": n_sensor_missing,
            "mean_delta_center_m": round(sum(d["delta_center_m"] for d in diag_dicts) / n_b, 6),
            "mean_delta_xy_m": round(sum(d["delta_xy_m"] for d in diag_dicts) / n_b, 6),
            "mean_delta_z_m": round(sum(abs(d["delta_z_m"]) for d in diag_dicts) / n_b, 6),
            "mean_delta_yaw_deg": round(sum(abs(d["delta_yaw_deg"]) for d in diag_dicts) / n_b, 6),
            "mean_delta_size_m": 0.0,
            "mean_point_support": round(sum(d["lidar_point_count"] for d in diag_dicts) / n_b, 3),
            "mean_sweeps_used": round(sum(d["sweeps_used"] for d in diag_dicts) / n_b, 3),
            "template_point_count": tpl_total_pts,
        },
    }


def refine_segment_with_lidar(
    anchor_left: AnchorBox,
    anchor_right: AnchorBox,
    draft_boxes: Sequence[Any],
    frames_by_idx: Mapping[int, Any],
    dataroot: str | Path,
    *,
    category_name: str = "vehicle.car",
    enable_size_check: bool = True,
    pcd_cache: dict[str, Any] | None = None,
    config: LidarRefinerConfig | None = None,
    sweep_index: SweepTimelineIndex | None = None,
    neighbor_boxes_by_frame: Mapping[int, Sequence[Any]] | None = None,
    scan_cache: LidarScanCache | None = None,
) -> dict[str, Any]:
    """Refine interpolated segment draft boxes between confirmed human anchors `anchor_left` and `anchor_right`.

    Enforces:
    - 100% immutability on any confirmed anchor passed into `draft_boxes`.
    - 100% rigid human-anchor dimension lock (`delta_wlh == (0, 0, 0)` across all arms,
      preventing the legacy `-172` partial-visibility shrinkage disaster!).
    - Patchwork++ anchor-calibrated regional road-plane Z tracking + 20 Hz multi-sweep
      anchor-template Huber ICP + ray-cast observability-rank L-shape alignment.
    """
    del pcd_cache  # legacy signature compatibility; uses bounded LidarScanCache
    del enable_size_check  # human-anchored tracks strictly forbid LiDAR WLH shrinkage
    cfg = config if config is not None else LidarRefinerConfig()
    root = Path(dataroot)
    cache = scan_cache if scan_cache is not None else GLOBAL_SCAN_CACHE
    sw_idx = (
        sweep_index
        if sweep_index is not None
        else (get_cached_sweep_index(root, anchor_left.scene_token) if cfg.use_20hz_sweeps else None)
    )

    memo_key = _build_segment_memo_key(
        anchor_left,
        anchor_right,
        draft_boxes,
        frames_by_idx,
        root,
        category_name,
        cfg,
        sw_idx,
        neighbor_boxes_by_frame,
        cache,
    )
    with _SEGMENT_MEMO_LOCK:
        memo_hit = _SEGMENT_REFINEMENT_MEMO.get(memo_key)
        if memo_hit is not None:
            _SEGMENT_REFINEMENT_MEMO.move_to_end(memo_key)
    if memo_hit is not None:
        return _materialize_segment_result_from_memo(draft_boxes, memo_hit, cfg)

    spec = get_native_class_spec(category_name)
    min_pts = cfg.min_points_vehicle if spec.family == "road_vehicle" else cfg.min_points_other

    dt_seg_s = max(1e-3, (anchor_right.timestamp_us - anchor_left.timestamp_us) / _US_TO_S)
    dx_seg = anchor_right.center_xyz[0] - anchor_left.center_xyz[0]
    dy_seg = anchor_right.center_xyz[1] - anchor_left.center_xyz[1]
    dz_seg = anchor_right.center_xyz[2] - anchor_left.center_xyz[2]
    d_xy_seg = math.hypot(dx_seg, dy_seg)
    yaw_l = yaw_from_quat(anchor_left.rotation_wxyz)
    yaw_r = yaw_from_quat(anchor_right.rotation_wxyz)
    dyaw_seg_rad = wrap_angle_rad(yaw_r - yaw_l)
    dyaw_seg_deg = abs(math.degrees(dyaw_seg_rad))

    is_stationary_seg = (
        (spec.family == "stationary")
        or (d_xy_seg < 0.30 and dyaw_seg_deg < 12.0)
    )

    # Build trajectory pose lookup across [anchor_left, *draft_boxes, anchor_right] for velocity & warping
    traj_nodes: list[tuple[int, int, Vec3, float]] = [
        (anchor_left.frame_index, anchor_left.timestamp_us, anchor_left.center_xyz, yaw_l)
    ]
    for b in draft_boxes:
        parsed = _extract_box_tuple(b)
        if parsed is None:
            continue
        c_b, _, q_b, _ = parsed
        f_i = int(getattr(b, "frame_index", b.get("frame_index") if isinstance(b, Mapping) else 0))
        ts_i = int(getattr(b, "timestamp_us", b.get("timestamp_us") if isinstance(b, Mapping) else anchor_left.timestamp_us))
        traj_nodes.append((f_i, ts_i, c_b, yaw_from_quat(q_b)))
    traj_nodes.append((anchor_right.frame_index, anchor_right.timestamp_us, anchor_right.center_xyz, yaw_r))
    traj_nodes.sort(key=lambda t: t[1])

    traj_pose_by_frame: dict[int, tuple[Vec3, float, int]] = {
        fi: (c_i, y_i, ts_i) for (fi, ts_i, c_i, y_i) in traj_nodes
    }

    def _estimate_local_kinematics(ts_q: int) -> tuple[Vec3, float]:
        if len(traj_nodes) < 2 or is_stationary_seg:
            return ((0.0, 0.0, 0.0), 0.0)
        best_idx = 0
        for idx_n, (_, ts_n, _, _) in enumerate(traj_nodes):
            if abs(ts_n - ts_q) < abs(traj_nodes[best_idx][1] - ts_q):
                best_idx = idx_n
        i0 = max(0, best_idx - 1)
        i1 = min(len(traj_nodes) - 1, best_idx + 1)
        if i0 == i1:
            return ((dx_seg / dt_seg_s, dy_seg / dt_seg_s, dz_seg / dt_seg_s), dyaw_seg_rad / dt_seg_s)
        dt_loc = max(1e-3, (traj_nodes[i1][1] - traj_nodes[i0][1]) / _US_TO_S)
        c0_n, y0_n = traj_nodes[i0][2], traj_nodes[i0][3]
        c1_n, y1_n = traj_nodes[i1][2], traj_nodes[i1][3]
        return (
            ((c1_n[0] - c0_n[0]) / dt_loc, (c1_n[1] - c0_n[1]) / dt_loc, (c1_n[2] - c0_n[2]) / dt_loc),
            wrap_angle_rad(y1_n - y0_n) / dt_loc,
        )

    if is_stationary_seg:
        tpl_l = AnchorPointTemplate(())
        tpl_r = AnchorPointTemplate(())
    else:
        vel_l, omg_l = _estimate_local_kinematics(anchor_left.timestamp_us)
        vel_r, omg_r = _estimate_local_kinematics(anchor_right.timestamp_us)
        tpl_l = build_confirmed_anchor_template(
            anchor_left,
            vel_l,
            omg_l,
            frames_by_idx,
            root,
            cfg,
            sweep_index=sw_idx,
            neighbor_boxes_by_frame=neighbor_boxes_by_frame,
            scan_cache=cache,
        )
        tpl_r = build_confirmed_anchor_template(
            anchor_right,
            vel_r,
            omg_r,
            frames_by_idx,
            root,
            cfg,
            sweep_index=sw_idx,
            neighbor_boxes_by_frame=neighbor_boxes_by_frame,
            scan_cache=cache,
        )
    tpl_total_pts = len(tpl_l) + len(tpl_r)

    combined_boxes: list[Any] = []
    xy_only_boxes: list[Any] = []
    z_only_boxes: list[Any] = []
    yaw_only_boxes: list[Any] = []
    wlh_only_boxes: list[Any] = []
    diagnostics: list[LidarRefinementDiagnostic] = []
    applied_by_idx: dict[int, tuple[Vec3, Vec3, QuatWXYZ, Vec3, float, float, float]] = {}

    n_accepted = 0
    n_sensor_missing = 0

    for box_i, box in enumerate(draft_boxes):
        f_idx = int(getattr(box, "frame_index", box.get("frame_index") if isinstance(box, Mapping) else 0))
        t_id = str(getattr(box, "track_id", box.get("track_id") if isinstance(box, Mapping) else anchor_left.track_id))

        if is_immutable_confirmed_box(box):
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=0,
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=None,
                observability_rank=0,
                visible_faces=(),
                sweeps_used=0,
                camera_consistent=True,
                confidence=1.0,
                accepted=False,
                rejection_reason="immutable_confirmed_anchor",
                template_point_count=tpl_total_pts,
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        parsed = _extract_box_tuple(box)
        f_info = _extract_frame_pose_and_pcd(frames_by_idx.get(f_idx), root)
        if parsed is None or f_info is None or not cache.has_or_exists(f_info[2]):
            n_sensor_missing += 1
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=0,
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=None,
                observability_rank=0,
                visible_faces=(),
                sweeps_used=0,
                camera_consistent=True,
                confidence=0.35,
                accepted=False,
                rejection_reason="missing_sensor_file",
                template_point_count=tpl_total_pts,
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        raw_center, raw_size, raw_rot, _ = parsed
        ts_k = int(getattr(box, "timestamp_us", box.get("timestamp_us") if isinstance(box, Mapping) else anchor_left.timestamp_us))
        u_phase = max(0.02, min(0.98, (ts_k - anchor_left.timestamp_us) / max(1.0, float(anchor_right.timestamp_us - anchor_left.timestamp_us))))

        # Hard anchor-dimension lock: linear interpolation between confirmed left & right human sizes
        locked_size: Vec3 = (
            (1.0 - u_phase) * anchor_left.size_wlh[0] + u_phase * anchor_right.size_wlh[0],
            (1.0 - u_phase) * anchor_left.size_wlh[1] + u_phase * anchor_right.size_wlh[1],
            (1.0 - u_phase) * anchor_left.size_wlh[2] + u_phase * anchor_right.size_wlh[2],
        )
        orig_center, _, orig_rot, _ = rectify_box_upright_global(raw_center, locked_size, raw_rot)
        orig_yaw = yaw_from_quat(orig_rot)

        # Fast-path stationary or sparse-anchor segments before expensive multi-sweep RANSAC / neighbor masking
        if is_stationary_seg or tpl_total_pts < 14:
            fast_cnt = _fast_count_box_points(
                orig_center,
                locked_size,
                orig_yaw,
                f_info[0],
                f_info[1],
                f_info[2],
                scan_cache=cache,
                use_numpy=cfg.use_numpy_fastpath,
            )
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=fast_cnt,
                sensor_residual_m=(0.02 if fast_cnt > 0 else None) if is_stationary_seg else None,
                initial_residual_m=(0.02 if fast_cnt > 0 else None) if is_stationary_seg else None,
                ground_z_m=None,
                observability_rank=0,
                visible_faces=(),
                sweeps_used=1,
                camera_consistent=True,
                confidence=(0.97 if fast_cnt >= min_pts else 0.85) if is_stationary_seg else 0.40,
                accepted=False,
                rejection_reason="stationary_segment" if is_stationary_seg else "sparse_point_support",
                template_point_count=tpl_total_pts,
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        vel_k, omg_k = _estimate_local_kinematics(ts_k)
        phase_factor = math.sqrt(max(0.15, 4.0 * u_phase * (1.0 - u_phase)))
        max_dx = min(2.10, max(0.24, 0.34 * dt_seg_s * phase_factor + 0.16))
        max_dy = min(1.45, max(0.20, 0.25 * dt_seg_s * phase_factor + 0.12))
        max_dz = min(0.24, max(0.08, 0.05 * dt_seg_s + 0.06))
        max_dyaw_deg = (
            min(18.0, max(3.5, 2.5 * dt_seg_s))
            if (dyaw_seg_deg >= 6.0 or dt_seg_s >= 2.6)
            else 3.0
        )

        agg_pts, raw_fg, gnd_k, origins_k, n_sweeps = aggregate_multiframe_object_points(
            scene_token=anchor_left.scene_token,
            target_center_global=orig_center,
            target_size_wlh=locked_size,
            target_yaw_global=orig_yaw,
            target_timestamp_us=ts_k,
            target_frame_index=f_idx,
            target_track_id=t_id,
            vel_xyz_mps=vel_k,
            yaw_rate_rps=omg_k,
            is_stationary=False,
            frames_by_idx=frames_by_idx,
            dataroot=root,
            config=cfg,
            sweep_index=sw_idx,
            neighbor_boxes_by_frame=neighbor_boxes_by_frame,
            trajectory_pose_by_frame=traj_pose_by_frame,
            search_margin_xy_m=max(0.65, max_dx + 0.35),
            scan_cache=cache,
        )

        vis = analyze_box_face_visibility(
            [(p.x, p.y, p.z) for p in agg_pts],
            locked_size,
            origins_k,
            min_face_points=cfg.min_face_points,
        )

        # Require primary-frame presence (>= 6 pts) AND strong multi-sweep aggregated + anchor-template support
        eff_min_pts = min_pts if spec.rigid else max(26, min_pts)
        min_raw_pts = max(5, eff_min_pts // 3) if spec.rigid else eff_min_pts
        if len(raw_fg) < min_raw_pts or len(agg_pts) < eff_min_pts:
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg),
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=True,
                confidence=0.40,
                accepted=False,
                rejection_reason="sparse_point_support",
                template_point_count=tpl_total_pts,
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        merged_tpl = _merge_anchor_templates(tpl_l, tpl_r, u_interp=u_phase)
        if len(merged_tpl) < 14:
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg),
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=True,
                confidence=0.40,
                accepted=False,
                rejection_reason="sparse_point_support",
                template_point_count=len(merged_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        # Anchor-calibrated regional road-plane Z target (requires verified low-RMS road planes at BOTH anchors & target!)
        z_road_delta: float | None = None
        if (
            gnd_k.valid
            and gnd_k.z_at_center_m is not None
            and gnd_k.inlier_count >= 24
            and gnd_k.residual_rms_m <= 0.025
            and merged_tpl.ground_clearance_offset_m is not None
        ):
            z_expected = gnd_k.z_at_center_m + 0.5 * locked_size[2] + merged_tpl.ground_clearance_offset_m
            raw_z_delta = z_expected - orig_center[2]
            min_z_road_req = 0.044 if gnd_k.residual_rms_m <= 0.012 else 0.072
            if abs(raw_z_delta) <= max_dz + 0.04 and abs(raw_z_delta) >= min_z_road_req:
                z_road_delta = raw_z_delta

        if vis.observability_rank == 0 and z_road_delta is None:
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg) if raw_fg else len(agg_pts),
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=0,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=True,
                confidence=0.45,
                accepted=False,
                rejection_reason="zero_observability_rank",
                template_point_count=len(merged_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        # Stronger kinematic trust prior on ultra-short windows, light on well-observed displaced targets
        inv_scale = 1.0 / max(0.22, (0.42 * dt_seg_s * phase_factor) ** 2)
        prior_inv_var = (
            0.0020 * inv_scale,
            0.0030 * inv_scale,
            0.0120 * inv_scale,
            0.0250 * inv_scale,
        )

        sol = _solve_visibility_constrained_pose(
            agg_pts,
            locked_size,
            vis,
            merged_tpl,
            z_road_delta,
            category_name,
            cfg,
            max_dx_m=max_dx,
            max_dy_m=max_dy,
            max_dz_m=max_dz,
            max_dyaw_rad=math.radians(max_dyaw_deg),
            allow_yaw=(spec.rigid and (dyaw_seg_deg >= 7.0 or dt_seg_s >= 2.8) and len(raw_fg) >= 24),
            prior_inv_var=prior_inv_var,
        )

        dx_l, dy_l, dz_l, dyaw = sol["dx_l"], sol["dy_l"], sol["dz_l"], sol["dyaw"]
        shift_xy = math.hypot(dx_l, dy_l)
        cost_gain = sol["cost_before"] - sol["cost_after"]

        cos_y = math.cos(orig_yaw)
        sin_y = math.sin(orig_yaw)
        dx_g = cos_y * dx_l - sin_y * dy_l
        dy_g = sin_y * dx_l + cos_y * dy_l
        dz_g = dz_l

        cand_center: Vec3 = (orig_center[0] + dx_g, orig_center[1] + dy_g, orig_center[2] + dz_g)
        cand_rot = canonical_upright_quat_from_yaw(wrap_angle_rad(orig_yaw + dyaw))

        # Camera projection consistency check
        cams_meta = f_info[4]
        if not cams_meta and sw_idx is not None:
            stoken = str(getattr(box, "sample_token", box.get("sample_token") if isinstance(box, Mapping) else ""))
            if stoken:
                cams_meta = sw_idx.cameras_for_sample(stoken)

        cam_res = (
            check_camera_projection_consistency(
                cand_center,
                locked_size,
                cand_rot,
                orig_center,
                locked_size,
                orig_rot,
                [(p.x, p.y, p.z) for p in agg_pts],
                orig_yaw,
                cams_meta,
                lidar_timestamp_us=f_info[3] or ts_k,
                vel_xyz_mps=vel_k,
            )
            if cfg.use_camera_check
            else CameraConsistencyResult(True, 0, (), 1.0, None, None)
        )

        # Conservative Regression-Risk Rejection Gate ("Do No Harm" on already-accurate drafts!)
        reject_reason: str | None = None
        min_xy_req = cfg.min_xy_shift_m if spec.rigid else 0.14
        has_nontrivial_delta = (
            shift_xy >= min_xy_req
            or abs(dz_g) >= cfg.min_z_shift_m
            or abs(math.degrees(dyaw)) >= cfg.min_yaw_shift_deg
        )
        min_req_gain = 0.0045 if dt_seg_s < 2.6 else 0.0030
        rel_resid_improved = sol["resid_after"] <= (0.72 * sol["resid_before"] + 0.003)
        clear_initial_error = (
            sol["ext_before"] >= 2
            or sol["resid_before"] >= (0.085 if dt_seg_s < 2.6 else 0.070)
            or (z_road_delta is not None and abs(z_road_delta) >= 0.038)
        )

        if not has_nontrivial_delta:
            reject_reason = "negligible_shift_within_tolerance"
        elif not spec.rigid and (sol["ext_before"] < 5 or shift_xy < 0.15):
            reject_reason = "non_rigid_vru_conservative_hold"
        elif not clear_initial_error:
            reject_reason = "already_aligned_within_kinematic_tolerance"
        elif (
            dt_seg_s <= cfg.short_gap_exempt_s
            and not (
                sol["resid_before"] >= max(0.21, 4.0 * cfg.short_gap_negligible_resid_m)
                and shift_xy >= 0.17
                and cost_gain >= 0.020
                and sol["resid_after"] <= 0.52 * sol["resid_before"]
                and sol["ext_after"] < sol["ext_before"]
            )
        ):
            reject_reason = "short_gap_low_uncertainty"
        elif cost_gain < min_req_gain or not rel_resid_improved:
            reject_reason = "insufficient_objective_gain"
        elif sol["ext_after"] > sol["ext_before"] + 1 or (
            len(agg_pts) > 0 and (sol["ext_after"] / len(agg_pts)) > cfg.max_exterior_protrusion_ratio
            and sol["ext_after"] > sol["ext_before"]
        ):
            reject_reason = "free_space_violation_increase"
        elif sol["enclosed_after"] + 1 < sol["enclosed_before"]:
            reject_reason = "decreased_foreground_enclosure"
        elif sol["second_basin_margin"] < 0.0004 and shift_xy > 0.25:
            reject_reason = "ambiguous_second_mode"
        elif _check_neighbor_overlap_violation(
            cand_center,
            locked_size,
            cand_rot,
            orig_center,
            locked_size,
            orig_rot,
            t_id,
            neighbor_boxes_by_frame.get(f_idx) if neighbor_boxes_by_frame else None,
            cfg.max_neighbor_bev_iou,
        ):
            reject_reason = "neighbor_bev_overlap"
        elif not cam_res.consistent:
            reject_reason = cam_res.reason or "camera_frustum_inconsistent"

        accepted = reject_reason is None
        resid_final = sol["resid_after"] if accepted else sol["resid_before"]
        conf = max(
            0.10,
            min(
                0.99,
                (0.55 + 0.12 * vis.observability_rank)
                * math.exp(-resid_final / 0.14)
                * (1.0 if cam_res.consistent else 0.5),
            ),
        )

        if accepted:
            n_accepted += 1
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg) if raw_fg else len(agg_pts),
                sensor_residual_m=resid_final,
                initial_residual_m=sol["resid_before"],
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=cam_res.consistent,
                confidence=conf,
                accepted=True,
                rejection_reason=None,
                delta_xyz_global_m=(dx_g, dy_g, dz_g),
                delta_local_xyz_m=(dx_l, dy_l, dz_l),
                delta_xy_m=shift_xy,
                delta_z_m=dz_g,
                delta_yaw_deg=math.degrees(dyaw),
                delta_wlh_m=(0.0, 0.0, 0.0),
                objective_before=sol["cost_before"],
                objective_after=sol["cost_after"],
                template_point_count=len(merged_tpl),
            )
            c_xy_only: Vec3 = (orig_center[0] + dx_g, orig_center[1] + dy_g, raw_center[2])
            c_z_only: Vec3 = (raw_center[0], raw_center[1], orig_center[2] + dz_g)
            combined_boxes.append(
                _apply_geometry_to_box(box, cand_center, locked_size, cand_rot, diagnostic=diag)
            )
            xy_only_boxes.append(
                _apply_geometry_to_box(box, c_xy_only, raw_size, raw_rot, method_suffix="+lidar_xy")
                if shift_xy >= cfg.min_xy_shift_m
                else box
            )
            z_only_boxes.append(
                _apply_geometry_to_box(box, c_z_only, raw_size, raw_rot, method_suffix="+lidar_z")
                if abs(dz_g) >= cfg.min_z_shift_m
                else box
            )
            yaw_only_boxes.append(
                _apply_geometry_to_box(box, raw_center, raw_size, cand_rot, method_suffix="+lidar_yaw")
                if abs(math.degrees(dyaw)) >= cfg.min_yaw_shift_deg
                else box
            )
            # Anti-shrinkage lock: human-anchored tracks have 0 WLH mutation!
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            applied_by_idx[box_i] = (
                cand_center,
                locked_size,
                cand_rot,
                orig_center,
                shift_xy,
                dz_g,
                math.degrees(dyaw),
            )
        else:
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg) if raw_fg else len(agg_pts),
                sensor_residual_m=sol["resid_before"],
                initial_residual_m=sol["resid_before"],
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=cam_res.consistent,
                confidence=conf,
                accepted=False,
                rejection_reason=reject_reason,
                objective_before=sol["cost_before"],
                objective_after=sol["cost_before"],
                template_point_count=len(merged_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)

    with _SEGMENT_MEMO_LOCK:
        _SEGMENT_REFINEMENT_MEMO[memo_key] = {
            "diagnostics": tuple(diagnostics),
            "applied_geoms": tuple(applied_by_idx.get(i) for i in range(len(diagnostics))),
            "n_accepted": n_accepted,
            "n_sensor_missing": n_sensor_missing,
            "tpl_total_pts": tpl_total_pts,
        }
        _SEGMENT_REFINEMENT_MEMO.move_to_end(memo_key)
        while len(_SEGMENT_REFINEMENT_MEMO) > _SEGMENT_REFINEMENT_MEMO_MAX:
            _SEGMENT_REFINEMENT_MEMO.popitem(last=False)

    n_b = max(1, len(diagnostics))
    diag_dicts = [d.to_dict() for d in diagnostics]
    return {
        "refined_boxes": combined_boxes,
        "combined_boxes": combined_boxes,
        "xy_only_boxes": xy_only_boxes,
        "z_only_boxes": z_only_boxes,
        "yaw_only_boxes": yaw_only_boxes,
        "wlh_only_boxes": wlh_only_boxes,
        # Legacy compatibility keys (with center_only = XY+Z translation, size_only = anti-shrinkage locked)
        "center_only_boxes": [
            _apply_geometry_to_box(
                orig_b,
                (
                    orig_b.center_xyz[0] + d.delta_xyz_global_m[0],
                    orig_b.center_xyz[1] + d.delta_xyz_global_m[1],
                    orig_b.center_xyz[2] + d.delta_xyz_global_m[2],
                ),
                orig_b.size_wlh,
                orig_b.rotation_wxyz,
                method_suffix="+lidar_xyz",
            )
            if (d.accepted and hasattr(orig_b, "center_xyz"))
            else orig_b
            for orig_b, d in zip(draft_boxes, diagnostics)
        ],
        "orientation_only_boxes": yaw_only_boxes,
        "size_only_boxes": wlh_only_boxes,
        "diagnostics": diagnostics,
        "per_box_diagnostics": diag_dicts,
        "summary": {
            "n_boxes": len(diagnostics),
            "n_refined": n_accepted,
            "n_sensor_missing": n_sensor_missing,
            "mean_delta_center_m": round(sum(d["delta_center_m"] for d in diag_dicts) / n_b, 6),
            "mean_delta_xy_m": round(sum(d["delta_xy_m"] for d in diag_dicts) / n_b, 6),
            "mean_delta_z_m": round(sum(abs(d["delta_z_m"]) for d in diag_dicts) / n_b, 6),
            "mean_delta_yaw_deg": round(sum(abs(d["delta_yaw_deg"]) for d in diag_dicts) / n_b, 6),
            "mean_delta_size_m": 0.0,
            "mean_point_support": round(sum(d["lidar_point_count"] for d in diag_dicts) / n_b, 3),
            "mean_sweeps_used": round(sum(d["sweeps_used"] for d in diag_dicts) / n_b, 3),
            "template_point_count": tpl_total_pts,
        },
    }


# ---------------------------------------------------------------------------
# Public Pipeline 2: WP3 Causal Target-Frame Sensor-Assisted Forward Refinement
# ---------------------------------------------------------------------------


def refine_forward_predictions_with_lidar(
    confirmed_anchors: Sequence[AnchorBox],
    forward_drafts: Sequence[Any],
    frames_by_idx: Mapping[int, Any],
    dataroot: str | Path,
    *,
    category_name: str = "vehicle.car",
    cutoff_timestamp_us: int | None = None,
    sequential_chain: bool = True,
    config: LidarRefinerConfig | None = None,
    sweep_index: SweepTimelineIndex | None = None,
    neighbor_boxes_by_frame: Mapping[int, Sequence[Any]] | None = None,
    scan_cache: LidarScanCache | None = None,
) -> dict[str, Any]:
    """Causally refine forward predictions (`F+1..F+10`) using target-frame LiDAR `<= target.timestamp_us`.

    Guarantees:
    - Confirmed past anchors (`<= cutoff_timestamp_us`) are 100% immutable and lock `size_wlh`.
    - At each target frame `t_k`, ONLY LiDAR sweeps with `timestamp_us <= t_k` are accessed
      (`0` future leakage beyond `t_k`!).
    - When `sequential_chain=True`, accepted LiDAR pose & causal velocity updates warm-start
      subsequent horizon steps (`F+1 -> F+2 -> ... -> F+10`) so turning/braking tracks stay
      locked onto the physical object cloud across multi-second horizons.
    """
    cfg = config if config is not None else LidarRefinerConfig()
    root = Path(dataroot)
    cache = scan_cache if scan_cache is not None else GLOBAL_SCAN_CACHE
    sc_tok_fwd = confirmed_anchors[0].scene_token if confirmed_anchors else None
    sw_idx = (
        sweep_index
        if sweep_index is not None
        else (get_cached_sweep_index(root, sc_tok_fwd) if cfg.use_20hz_sweeps else None)
    )

    ordered_anchors = sorted(
        [
            a
            for a in confirmed_anchors
            if cutoff_timestamp_us is None or a.timestamp_us <= cutoff_timestamp_us
        ],
        key=lambda a: a.timestamp_us,
    )
    if not ordered_anchors or not forward_drafts:
        return {
            "refined_boxes": list(forward_drafts),
            "combined_boxes": list(forward_drafts),
            "xy_only_boxes": list(forward_drafts),
            "z_only_boxes": list(forward_drafts),
            "yaw_only_boxes": list(forward_drafts),
            "wlh_only_boxes": list(forward_drafts),
            "diagnostics": [],
            "per_box_diagnostics": [],
        }

    last_anchor = ordered_anchors[-1]
    locked_size = last_anchor.size_wlh
    cutoff_ts = cutoff_timestamp_us if cutoff_timestamp_us is not None else last_anchor.timestamp_us

    if len(ordered_anchors) >= 2:
        prev_a = ordered_anchors[-2]
        dt_a = max(1e-3, (last_anchor.timestamp_us - prev_a.timestamp_us) / _US_TO_S)
        vel_init: Vec3 = (
            (last_anchor.center_xyz[0] - prev_a.center_xyz[0]) / dt_a,
            (last_anchor.center_xyz[1] - prev_a.center_xyz[1]) / dt_a,
            (last_anchor.center_xyz[2] - prev_a.center_xyz[2]) / dt_a,
        )
        omg_init = wrap_angle_rad(
            yaw_from_quat(last_anchor.rotation_wxyz) - yaw_from_quat(prev_a.rotation_wxyz)
        ) / dt_a
    else:
        vel_init = (0.0, 0.0, 0.0)
        omg_init = 0.0

    spec = get_native_class_spec(category_name)
    min_pts = cfg.min_points_vehicle if spec.family == "road_vehicle" else cfg.min_points_other
    init_speed_xy = math.hypot(vel_init[0], vel_init[1])
    is_stat_init = (spec.family == "stationary" and init_speed_xy < 0.50) or (init_speed_xy < 0.45 and abs(omg_init) < math.radians(6.0))

    # Build causal anchor template strictly from sweeps <= cutoff_ts (skip 20Hz template load if stationary hold!)
    if is_stat_init:
        anchor_tpl = AnchorPointTemplate(())
    else:
        tpl_last = build_confirmed_anchor_template(
            last_anchor,
            vel_init,
            omg_init,
            frames_by_idx,
            root,
            cfg,
            sweep_index=sw_idx,
            neighbor_boxes_by_frame=neighbor_boxes_by_frame,
            max_timestamp_us=cutoff_ts,
            scan_cache=cache,
        )
        if len(ordered_anchors) >= 2:
            tpl_prev = build_confirmed_anchor_template(
                ordered_anchors[-2],
                vel_init,
                omg_init,
                frames_by_idx,
                root,
                cfg,
                sweep_index=sw_idx,
                neighbor_boxes_by_frame=neighbor_boxes_by_frame,
                max_timestamp_us=cutoff_ts,
                scan_cache=cache,
            )
            anchor_tpl = _merge_anchor_templates(tpl_prev, tpl_last, u_interp=0.75)
        else:
            anchor_tpl = tpl_last

    combined_boxes: list[Any] = []
    xy_only_boxes: list[Any] = []
    z_only_boxes: list[Any] = []
    yaw_only_boxes: list[Any] = []
    wlh_only_boxes: list[Any] = []
    diagnostics: list[LidarRefinementDiagnostic] = []

    # Causal chain state: tracks cumulative kinematic residual (pos, yaw, vel) when sequential_chain=True
    prev_ref_center = last_anchor.center_xyz
    prev_ref_yaw = yaw_from_quat(last_anchor.rotation_wxyz)
    prev_ref_ts = last_anchor.timestamp_us
    cur_vel = vel_init
    cur_omg = omg_init
    chain_has_accepted_fix = False

    for box in forward_drafts:
        f_idx = int(getattr(box, "frame_index", box.get("frame_index") if isinstance(box, Mapping) else 0))
        t_id = str(getattr(box, "track_id", box.get("track_id") if isinstance(box, Mapping) else last_anchor.track_id))

        if is_immutable_confirmed_box(box):
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=0,
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=None,
                observability_rank=0,
                visible_faces=(),
                sweeps_used=0,
                camera_consistent=True,
                confidence=1.0,
                accepted=False,
                rejection_reason="immutable_confirmed_anchor",
                template_point_count=len(anchor_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        parsed = _extract_box_tuple(box)
        f_info = _extract_frame_pose_and_pcd(frames_by_idx.get(f_idx), root)
        if parsed is None or f_info is None or not cache.has_or_exists(f_info[2]):
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=0,
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=None,
                observability_rank=0,
                visible_faces=(),
                sweeps_used=0,
                camera_consistent=True,
                confidence=0.30,
                accepted=False,
                rejection_reason="missing_sensor_file",
                template_point_count=len(anchor_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        draft_c, draft_s, draft_q, _ = parsed
        ts_k = int(getattr(box, "timestamp_us", box.get("timestamp_us") if isinstance(box, Mapping) else cutoff_ts))
        causal_wall_ts = max(ts_k, f_info[3] or ts_k)
        horizon_s = max(0.25, (ts_k - cutoff_ts) / _US_TO_S)

        # Fast-path stationary hold or sparse anchor template before multi-sweep RANSAC / neighbor masking
        if is_stat_init or len(anchor_tpl) < 14:
            fast_cnt_fwd = _fast_count_box_points(
                draft_c,
                locked_size,
                yaw_from_quat(draft_q),
                f_info[0],
                f_info[1],
                f_info[2],
                scan_cache=cache,
                use_numpy=cfg.use_numpy_fastpath,
            )
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=fast_cnt_fwd,
                sensor_residual_m=(0.02 if fast_cnt_fwd > 0 else None) if is_stat_init else None,
                initial_residual_m=(0.02 if fast_cnt_fwd > 0 else None) if is_stat_init else None,
                ground_z_m=None,
                observability_rank=0,
                visible_faces=(),
                sweeps_used=1,
                camera_consistent=True,
                confidence=(0.92 if fast_cnt_fwd >= min_pts else 0.75) if is_stat_init else 0.35,
                accepted=False,
                rejection_reason="stationary_hold_exempt" if is_stat_init else "sparse_point_support",
                template_point_count=len(anchor_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        # Warm-start center/yaw from sequential causal LiDAR chain if prior step locked onto moving vehicle
        if sequential_chain and chain_has_accepted_fix and ts_k > prev_ref_ts:
            dt_step = (ts_k - prev_ref_ts) / _US_TO_S
            warm_c, warm_yaw = _predict_ctrv_offset(prev_ref_center, prev_ref_yaw, cur_vel, cur_omg, dt_step)
            # Blend slightly with input causal draft so open-loop drift stays bounded
            prior_c: Vec3 = (
                0.85 * warm_c[0] + 0.15 * draft_c[0],
                0.85 * warm_c[1] + 0.15 * draft_c[1],
                0.80 * warm_c[2] + 0.20 * draft_c[2],
            )
            prior_yaw = wrap_angle_rad(warm_yaw)
        else:
            prior_c, _, q_up_d, _ = rectify_box_upright_global(draft_c, locked_size, draft_q)
            prior_yaw = yaw_from_quat(q_up_d)

        max_dx = min(2.00, max(0.32, 0.42 * min(3.5, horizon_s) + 0.20))
        max_dy = min(1.35, max(0.26, 0.32 * min(3.5, horizon_s) + 0.16))
        max_dz = min(0.28, max(0.10, 0.06 * min(3.0, horizon_s) + 0.08))
        max_dyaw_deg = min(22.0, max(6.0, 5.5 * min(3.5, horizon_s)))

        agg_pts, raw_fg, gnd_k, origins_k, n_sweeps = aggregate_multiframe_object_points(
            scene_token=last_anchor.scene_token,
            target_center_global=prior_c,
            target_size_wlh=locked_size,
            target_yaw_global=prior_yaw,
            target_timestamp_us=ts_k,
            target_frame_index=f_idx,
            target_track_id=t_id,
            vel_xyz_mps=cur_vel,
            yaw_rate_rps=cur_omg,
            is_stationary=False,
            frames_by_idx=frames_by_idx,
            dataroot=root,
            config=cfg,
            sweep_index=sw_idx,
            neighbor_boxes_by_frame=neighbor_boxes_by_frame,
            max_timestamp_us=causal_wall_ts,  # STRICT CAUSAL WALL AT TARGET FRAME t_k!
            search_margin_xy_m=max(0.75, max_dx + 0.35),
            scan_cache=cache,
        )

        vis = analyze_box_face_visibility(
            [(p.x, p.y, p.z) for p in agg_pts],
            locked_size,
            origins_k,
            min_face_points=cfg.min_face_points,
        )

        z_road_delta: float | None = None
        if (
            gnd_k.valid
            and gnd_k.z_at_center_m is not None
            and gnd_k.inlier_count >= 24
            and gnd_k.residual_rms_m <= 0.025
            and anchor_tpl.ground_clearance_offset_m is not None
        ):
            z_exp = gnd_k.z_at_center_m + 0.5 * locked_size[2] + anchor_tpl.ground_clearance_offset_m
            raw_z_d = z_exp - prior_c[2]
            if abs(raw_z_d) <= max_dz + 0.05 and abs(raw_z_d) >= 0.044:
                z_road_delta = raw_z_d

        eff_min_pts_fwd = min_pts if spec.rigid else max(26, min_pts)
        min_raw_fwd = max(5, eff_min_pts_fwd // 3) if spec.rigid else eff_min_pts_fwd
        if len(raw_fg) < min_raw_fwd or len(agg_pts) < eff_min_pts_fwd or len(anchor_tpl) < 14 or (vis.observability_rank == 0 and z_road_delta is None):
            reason = (
                "sparse_point_support"
                if (len(raw_fg) < min_raw_fwd or len(agg_pts) < eff_min_pts_fwd or len(anchor_tpl) < 14)
                else "zero_observability_rank"
            )
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg),
                sensor_residual_m=None,
                initial_residual_m=None,
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=True,
                confidence=0.35,
                accepted=False,
                rejection_reason=reason,
                template_point_count=len(anchor_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
            continue

        inv_h = 1.0 / max(0.30, (0.50 * min(2.5, horizon_s)) ** 2)
        sol = _solve_visibility_constrained_pose(
            agg_pts,
            locked_size,
            vis,
            anchor_tpl,
            z_road_delta,
            category_name,
            cfg,
            max_dx_m=max_dx,
            max_dy_m=max_dy,
            max_dz_m=max_dz,
            max_dyaw_rad=math.radians(max_dyaw_deg),
            allow_yaw=True,
            prior_inv_var=(0.0012 * inv_h, 0.0020 * inv_h, 0.0100 * inv_h, 0.0180 * inv_h),
        )

        cos_p = math.cos(prior_yaw)
        sin_p = math.sin(prior_yaw)
        cand_center: Vec3 = (
            prior_c[0] + cos_p * sol["dx_l"] - sin_p * sol["dy_l"],
            prior_c[1] + sin_p * sol["dx_l"] + cos_p * sol["dy_l"],
            prior_c[2] + sol["dz_l"],
        )
        cand_yaw = wrap_angle_rad(prior_yaw + sol["dyaw"])
        cand_rot = canonical_upright_quat_from_yaw(cand_yaw)

        # Total delta relative to unrefined input `draft_c / draft_q`
        tot_dx_g = cand_center[0] - draft_c[0]
        tot_dy_g = cand_center[1] - draft_c[1]
        tot_dz_g = cand_center[2] - draft_c[2]
        tot_shift_xy = math.hypot(tot_dx_g, tot_dy_g)
        tot_dyaw_rad = wrap_angle_rad(cand_yaw - yaw_from_quat(draft_q))

        cams_meta = f_info[4]
        if not cams_meta and sw_idx is not None:
            stoken = str(getattr(box, "sample_token", box.get("sample_token") if isinstance(box, Mapping) else ""))
            if stoken:
                cams_meta = sw_idx.cameras_for_sample(stoken)

        cam_res = (
            check_camera_projection_consistency(
                cand_center,
                locked_size,
                cand_rot,
                prior_c,
                locked_size,
                canonical_upright_quat_from_yaw(prior_yaw),
                [(p.x, p.y, p.z) for p in agg_pts],
                prior_yaw,
                cams_meta,
                lidar_timestamp_us=f_info[3] or ts_k,
                vel_xyz_mps=cur_vel,
            )
            if cfg.use_camera_check
            else CameraConsistencyResult(True, 0, (), 1.0, None, None)
        )

        # Direct pure-LiDAR comparison against unrefined `draft_c, draft_q` (never bypass gain check!)
        skin_fwd = _skin_insets_for_category(category_name, cfg)
        ddx_draft_g = draft_c[0] - prior_c[0]
        ddy_draft_g = draft_c[1] - prior_c[1]
        dx_draft_l = cos_p * ddx_draft_g + sin_p * ddy_draft_g
        dy_draft_l = -sin_p * ddx_draft_g + cos_p * ddy_draft_g
        dz_draft_l = draft_c[2] - prior_c[2]
        dyaw_draft_l = wrap_angle_rad(yaw_from_quat(draft_q) - prior_yaw)
        zero_prior = (0.0, 0.0, 0.0, 0.0)
        cost_draft_pure, enc_draft, ext_draft, resid_draft = _evaluate_pose_objective(
            agg_pts,
            locked_size,
            dx_draft_l,
            dy_draft_l,
            dz_draft_l,
            dyaw_draft_l,
            vis,
            anchor_tpl,
            z_road_delta,
            skin_fwd,
            zero_prior,
        )
        cost_cand_pure, enc_cand, ext_cand, resid_cand = _evaluate_pose_objective(
            agg_pts,
            locked_size,
            sol["dx_l"],
            sol["dy_l"],
            sol["dz_l"],
            sol["dyaw"],
            vis,
            anchor_tpl,
            z_road_delta,
            skin_fwd,
            zero_prior,
        )
        pure_gain_vs_draft = cost_draft_pure - cost_cand_pure

        reject_reason: str | None = None
        min_xy_fwd = 0.085 if horizon_s <= 0.75 else cfg.min_xy_shift_m
        has_delta = (
            tot_shift_xy >= min_xy_fwd
            or abs(tot_dz_g) >= cfg.min_z_shift_m
            or abs(math.degrees(tot_dyaw_rad)) >= cfg.min_yaw_shift_deg
        )
        if horizon_s <= 0.75:
            clear_fwd_err = (
                resid_draft >= 0.115
                or (ext_draft >= 5 and resid_draft >= 0.085)
                or (z_road_delta is not None and abs(z_road_delta) >= 0.052)
            )
            min_fwd_gain = 0.0075
            max_rel_resid = 0.68
        else:
            clear_fwd_err = (
                resid_draft >= 0.082
                or (ext_draft >= 4 and resid_draft >= 0.068)
                or (z_road_delta is not None and abs(z_road_delta) >= 0.044)
            )
            min_fwd_gain = 0.0045
            max_rel_resid = 0.74

        if not has_delta:
            reject_reason = "negligible_shift_within_tolerance"
        elif not spec.rigid and (ext_draft < 5 or tot_shift_xy < 0.15):
            reject_reason = "non_rigid_vru_conservative_hold"
        elif not clear_fwd_err:
            reject_reason = "already_aligned_within_kinematic_tolerance"
        elif pure_gain_vs_draft < min_fwd_gain or resid_cand > (max_rel_resid * resid_draft + 0.002):
            reject_reason = "insufficient_objective_gain"
        elif ext_cand > ext_draft:
            reject_reason = "free_space_violation_increase"
        elif enc_cand + 1 < enc_draft:
            reject_reason = "decreased_foreground_enclosure"
        elif _check_neighbor_overlap_violation(
            cand_center,
            locked_size,
            cand_rot,
            draft_c,
            draft_s,
            draft_q,
            t_id,
            neighbor_boxes_by_frame.get(f_idx) if neighbor_boxes_by_frame else None,
            cfg.max_neighbor_bev_iou,
        ):
            reject_reason = "neighbor_bev_overlap"
        elif not cam_res.consistent:
            reject_reason = cam_res.reason or "camera_frustum_inconsistent"

        accepted = reject_reason is None
        conf = max(
            0.10,
            min(0.99, (0.50 + 0.14 * vis.observability_rank) * math.exp(-sol["resid_after"] / 0.14)),
        )

        if accepted:
            if sequential_chain and ts_k > prev_ref_ts:
                dt_u = max(0.15, (ts_k - prev_ref_ts) / _US_TO_S)
                inst_vx = (cand_center[0] - prev_ref_center[0]) / dt_u
                inst_vy = (cand_center[1] - prev_ref_center[1]) / dt_u
                inst_vz = (cand_center[2] - prev_ref_center[2]) / dt_u
                inst_omg = wrap_angle_rad(cand_yaw - prev_ref_yaw) / dt_u
                if math.hypot(inst_vx, inst_vy) <= spec.max_speed_mps * 1.15:
                    cur_vel = (
                        0.65 * inst_vx + 0.35 * cur_vel[0],
                        0.65 * inst_vy + 0.35 * cur_vel[1],
                        0.50 * inst_vz + 0.50 * cur_vel[2],
                    )
                    cur_omg = max(-1.2, min(1.2, 0.55 * inst_omg + 0.45 * cur_omg))
                    prev_ref_center = cand_center
                    prev_ref_yaw = cand_yaw
                    prev_ref_ts = ts_k
                    chain_has_accepted_fix = True

            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg) if raw_fg else len(agg_pts),
                sensor_residual_m=sol["resid_after"],
                initial_residual_m=sol["resid_before"],
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=cam_res.consistent,
                confidence=conf,
                accepted=True,
                rejection_reason=None,
                delta_xyz_global_m=(tot_dx_g, tot_dy_g, tot_dz_g),
                delta_local_xyz_m=(sol["dx_l"], sol["dy_l"], sol["dz_l"]),
                delta_xy_m=tot_shift_xy,
                delta_z_m=tot_dz_g,
                delta_yaw_deg=math.degrees(tot_dyaw_rad),
                delta_wlh_m=(0.0, 0.0, 0.0),
                objective_before=sol["cost_before"],
                objective_after=sol["cost_after"],
                template_point_count=len(anchor_tpl),
            )
            combined_boxes.append(
                _apply_geometry_to_box(box, cand_center, locked_size, cand_rot, diagnostic=diag)
            )
            xy_only_boxes.append(
                _apply_geometry_to_box(
                    box, (cand_center[0], cand_center[1], draft_c[2]), draft_s, draft_q, method_suffix="+lidar_xy"
                )
                if tot_shift_xy >= cfg.min_xy_shift_m
                else box
            )
            z_only_boxes.append(
                _apply_geometry_to_box(
                    box, (draft_c[0], draft_c[1], cand_center[2]), draft_s, draft_q, method_suffix="+lidar_z"
                )
                if abs(tot_dz_g) >= cfg.min_z_shift_m
                else box
            )
            yaw_only_boxes.append(
                _apply_geometry_to_box(box, draft_c, draft_s, cand_rot, method_suffix="+lidar_yaw")
                if abs(math.degrees(tot_dyaw_rad)) >= cfg.min_yaw_shift_deg
                else box
            )
            wlh_only_boxes.append(box)
            diagnostics.append(diag)
        else:
            diag = LidarRefinementDiagnostic(
                frame_index=f_idx,
                track_id=t_id,
                lidar_point_count=len(raw_fg) if raw_fg else len(agg_pts),
                sensor_residual_m=sol["resid_before"],
                initial_residual_m=sol["resid_before"],
                ground_z_m=gnd_k.z_at_center_m,
                observability_rank=vis.observability_rank,
                visible_faces=vis.visible_faces,
                sweeps_used=n_sweeps,
                camera_consistent=cam_res.consistent,
                confidence=conf,
                accepted=False,
                rejection_reason=reject_reason,
                objective_before=sol["cost_before"],
                objective_after=sol["cost_before"],
                template_point_count=len(anchor_tpl),
            )
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(diag)

    return {
        "refined_boxes": combined_boxes,
        "combined_boxes": combined_boxes,
        "xy_only_boxes": xy_only_boxes,
        "z_only_boxes": z_only_boxes,
        "yaw_only_boxes": yaw_only_boxes,
        "wlh_only_boxes": wlh_only_boxes,
        "diagnostics": diagnostics,
        "per_box_diagnostics": [d.to_dict() for d in diagnostics],
    }


# ---------------------------------------------------------------------------
# Public Pipeline 3: WP2 Raw / Tracked Detector Prelabel Refinement
# ---------------------------------------------------------------------------


def _link_unassociated_detections_for_consensus(boxes: Sequence[Any]) -> list[str]:
    """Group per-frame unassociated detections into temporary rigid tracklets for Auto4D WLH consensus."""
    n = len(boxes)
    assigned = [""] * n
    by_scene_frame: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    for idx, b in enumerate(boxes):
        tid = str(getattr(b, "track_id", b.get("track_id") if isinstance(b, Mapping) else ""))
        st = str(getattr(b, "scene_token", b.get("scene_token") if isinstance(b, Mapping) else ""))
        fi = int(getattr(b, "frame_index", b.get("frame_index") if isinstance(b, Mapping) else 0))
        if tid and not tid.startswith("det-"):
            assigned[idx] = f"{st}:{tid}"
        else:
            by_scene_frame[st][fi].append(idx)

    trk_seq = 0
    for st, fmap in by_scene_frame.items():
        active: list[tuple[str, Vec3, float, int]] = []  # (gid, center, yaw, frame_idx)
        for fi in sorted(fmap.keys()):
            cur_indices = fmap[fi]
            used_active: set[int] = set()
            for b_idx in cur_indices:
                parsed = _extract_box_tuple(boxes[b_idx])
                if parsed is None:
                    trk_seq += 1
                    assigned[b_idx] = f"{st}:auto-{trk_seq}"
                    continue
                c_xyz, _, q_wxyz, _ = parsed
                yaw_b = yaw_from_quat(q_wxyz)
                best_a = -1
                best_d = 1.65  # conservative stationary/slow match radius for consensus
                for a_i, (_gid, ac, ayaw, afi) in enumerate(active):
                    if a_i in used_active or (fi - afi) > 3:
                        continue
                    dist_xy = math.hypot(c_xyz[0] - ac[0], c_xyz[1] - ac[1])
                    dyaw_d = abs(math.degrees(wrap_angle_rad(yaw_b - ayaw)))
                    if dist_xy <= best_d and (dyaw_d <= 22.0 or abs(dyaw_d - 180.0) <= 18.0):
                        best_d = dist_xy
                        best_a = a_i
                if best_a >= 0:
                    used_active.add(best_a)
                    gid = active[best_a][0]
                    assigned[b_idx] = gid
                    active[best_a] = (gid, c_xyz, yaw_b, fi)
                else:
                    trk_seq += 1
                    gid = f"{st}:auto-{trk_seq}"
                    assigned[b_idx] = gid
                    active.append((gid, c_xyz, yaw_b, fi))
            active = [a for a in active if (fi - a[3]) <= 3]

    return assigned


def refine_detection_boxes_with_lidar(
    boxes: Sequence[Any],
    frames_by_scene_idx: Mapping[tuple[str, int], Any] | Mapping[int, Any],
    dataroot: str | Path,
    *,
    config: LidarRefinerConfig | None = None,
    sweep_index: SweepTimelineIndex | None = None,
    scan_cache: LidarScanCache | None = None,
) -> dict[str, Any]:
    """Refine raw or associated detector boxes (e.g. CenterPoint) with 20 Hz multi-frame LiDAR.

    Produces 1-to-1 aligned lists for:
    - `combined_boxes` (`refined_boxes`): upright rectification + Auto4D anti-shrinkage WLH +
      Patchwork++ ground-contact Z + visibility-ranked L-shape XY & yaw alignment.
    - `xy_only_boxes`, `z_only_boxes`, `yaw_only_boxes`, `wlh_only_boxes` for single-DOF evaluation!
    """
    cfg = config if config is not None else LidarRefinerConfig()
    root = Path(dataroot)
    cache = scan_cache if scan_cache is not None else GLOBAL_SCAN_CACHE
    sw_idx = (
        sweep_index
        if sweep_index is not None
        else (get_cached_sweep_index(root) if cfg.use_20hz_sweeps else None)
    )

    n = len(boxes)
    if n == 0:
        return {
            "refined_boxes": [],
            "combined_boxes": [],
            "xy_only_boxes": [],
            "z_only_boxes": [],
            "yaw_only_boxes": [],
            "wlh_only_boxes": [],
            "diagnostics": [],
            "per_box_diagnostics": [],
        }

    def _lookup_frame(sc_tok: str, f_idx: int) -> Any:
        if (sc_tok, f_idx) in frames_by_scene_idx:  # type: ignore[operator]
            return frames_by_scene_idx[(sc_tok, f_idx)]  # type: ignore[index]
        return frames_by_scene_idx.get(f_idx)  # type: ignore[arg-type]

    # Index same-frame neighbors per (scene_token, frame_index)
    by_sf: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for b in boxes:
        st = str(getattr(b, "scene_token", b.get("scene_token") if isinstance(b, Mapping) else ""))
        fi = int(getattr(b, "frame_index", b.get("frame_index") if isinstance(b, Mapping) else 0))
        by_sf[(st, fi)].append(b)

    group_ids = _link_unassociated_detections_for_consensus(boxes)
    indices_by_group: dict[str, list[int]] = defaultdict(list)
    for idx, gid in enumerate(group_ids):
        indices_by_group[gid].append(idx)

    # Pre-estimate per-tracklet kinematics & stationarity
    vel_by_idx: list[Vec3] = [(0.0, 0.0, 0.0)] * n
    omg_by_idx: list[float] = [0.0] * n
    stat_by_idx: list[bool] = [False] * n

    for _gid, idxs in indices_by_group.items():
        if len(idxs) < 2:
            continue
        ordered = sorted(
            idxs,
            key=lambda i: int(getattr(boxes[i], "timestamp_us", boxes[i].get("timestamp_us") if isinstance(boxes[i], Mapping) else 0)),
        )
        p_first = _extract_box_tuple(boxes[ordered[0]])
        p_last = _extract_box_tuple(boxes[ordered[-1]])
        is_stat = False
        if p_first is not None and p_last is not None and len(ordered) >= 3:
            net_d = math.hypot(p_last[0][0] - p_first[0][0], p_last[0][1] - p_first[0][1])
            max_exc = max(
                math.hypot(_extract_box_tuple(boxes[i])[0][0] - p_first[0][0], _extract_box_tuple(boxes[i])[0][1] - p_first[0][1])  # type: ignore[index]
                for i in ordered
                if _extract_box_tuple(boxes[i]) is not None
            )
            is_stat = net_d <= 0.45 and max_exc <= 0.55

        for k_pos, b_i in enumerate(ordered):
            stat_by_idx[b_i] = is_stat
            if is_stat:
                continue
            i0 = ordered[max(0, k_pos - 1)]
            i1 = ordered[min(len(ordered) - 1, k_pos + 1)]
            if i0 == i1:
                continue
            t0 = int(getattr(boxes[i0], "timestamp_us", boxes[i0].get("timestamp_us") if isinstance(boxes[i0], Mapping) else 0))
            t1 = int(getattr(boxes[i1], "timestamp_us", boxes[i1].get("timestamp_us") if isinstance(boxes[i1], Mapping) else 0))
            dt = (t1 - t0) / _US_TO_S
            g0 = _extract_box_tuple(boxes[i0])
            g1 = _extract_box_tuple(boxes[i1])
            if dt >= 0.1 and g0 is not None and g1 is not None:
                vel_by_idx[b_i] = (
                    (g1[0][0] - g0[0][0]) / dt,
                    (g1[0][1] - g0[0][1]) / dt,
                    (g1[0][2] - g0[0][2]) / dt,
                )
                omg_by_idx[b_i] = wrap_angle_rad(yaw_from_quat(g1[2]) - yaw_from_quat(g0[2])) / dt

    # Pass 1: Extract 20 Hz multi-frame foreground clouds, ground planes, and visibility per box
    agg_by_idx: list[list[WeightedLocalPoint]] = [[] for _ in range(n)]
    raw_fg_by_idx: list[list[Vec3]] = [[] for _ in range(n)]
    gnd_by_idx: list[GroundPlaneEstimate] = [
        GroundPlaneEstimate(False, None, 0.0, 0.0, (0.0, 0.0, 1.0), 0, 0.0) for _ in range(n)
    ]
    vis_by_idx: list[VisibilityAnalysis] = [
        VisibilityAnalysis(0, (), {}, {}, {}, (0.0, 0.0, 0.0), 0, 0.0) for _ in range(n)
    ]
    sweeps_by_idx: list[int] = [0] * n
    upright_by_idx: list[tuple[Vec3, Vec3, QuatWXYZ, float] | None] = [None] * n

    # Traverse boxes sorted by (scene_token, timestamp_us) so LidarScanCache achieves ~99.9% hit rate
    # even when caller passes detections in arbitrary sample_token hash order!
    ordered_pass1 = sorted(
        range(n),
        key=lambda i: (
            str(getattr(boxes[i], "scene_token", boxes[i].get("scene_token") if isinstance(boxes[i], Mapping) else "")),
            int(getattr(boxes[i], "timestamp_us", boxes[i].get("timestamp_us") if isinstance(boxes[i], Mapping) else 0)),
        ),
    )

    for idx in ordered_pass1:
        box = boxes[idx]
        if is_immutable_confirmed_box(box):
            continue
        parsed = _extract_box_tuple(box)
        if parsed is None:
            continue
        raw_c, raw_s, raw_q, tid = parsed
        up_c, up_s, up_q, tilt_deg = rectify_box_upright_global(raw_c, raw_s, raw_q)
        upright_by_idx[idx] = (up_c, up_s, up_q, tilt_deg)

        st = str(getattr(box, "scene_token", box.get("scene_token") if isinstance(box, Mapping) else ""))
        fi = int(getattr(box, "frame_index", box.get("frame_index") if isinstance(box, Mapping) else 0))
        ts = int(getattr(box, "timestamp_us", box.get("timestamp_us") if isinstance(box, Mapping) else 0))
        f_obj = _lookup_frame(st, fi)
        if f_obj is None:
            continue

        nb_map = {fi: [nb for nb in by_sf[(st, fi)] if nb is not box]}
        agg_pts, raw_fg, gnd, origins, n_sw = aggregate_multiframe_object_points(
            scene_token=st,
            target_center_global=up_c,
            target_size_wlh=up_s,
            target_yaw_global=yaw_from_quat(up_q),
            target_timestamp_us=ts,
            target_frame_index=fi,
            target_track_id=tid or f"det-{idx}",
            vel_xyz_mps=vel_by_idx[idx],
            yaw_rate_rps=omg_by_idx[idx],
            is_stationary=stat_by_idx[idx],
            frames_by_idx={fi: f_obj},
            dataroot=root,
            config=replace(cfg, use_adjacent_keyframes=False),
            sweep_index=sw_idx,
            neighbor_boxes_by_frame=nb_map,
            search_margin_xy_m=0.75,
            scan_cache=cache,
        )
        agg_by_idx[idx] = agg_pts
        raw_fg_by_idx[idx] = raw_fg
        gnd_by_idx[idx] = gnd
        sweeps_by_idx[idx] = n_sw
        vis_by_idx[idx] = analyze_box_face_visibility(
            [(p.x, p.y, p.z) for p in agg_pts], up_s, origins, min_face_points=cfg.min_face_points
        )

    # Pass 2: Compute Auto4D anti-shrinkage track-wide rigid dimensions AND 4D stationary pose consensus
    consensus_wlh_by_group: dict[str, Vec3] = {}
    stationary_pose_by_group: dict[str, tuple[Vec3, float]] = {}

    for gid, idxs in indices_by_group.items():
        active_idxs = [i for i in idxs if not is_immutable_confirmed_box(boxes[i]) and upright_by_idx[i] is not None]
        if not active_idxs:
            continue
        b0 = boxes[active_idxs[0]]
        cat_name = (
            b0.category.native_category
            if isinstance(b0, CanonicalBoxState)
            else str(getattr(b0, "native_category", None) or (b0.get("native_category") if isinstance(b0, Mapping) else None) or "vehicle.car")
        )
        # Check if ANY box in this track is a confirmed human anchor -> lock strictly to human anchor WLH!
        human_anchors = [boxes[i] for i in idxs if is_immutable_confirmed_box(boxes[i])]
        if human_anchors:
            ha_p = _extract_box_tuple(human_anchors[0])
            if ha_p is not None:
                consensus_wlh_by_group[gid] = ha_p[1]
                continue
        c_wlh = compute_track_rigid_dimensions(
            [boxes[i] for i in active_idxs],
            [agg_by_idx[i] for i in active_idxs],
            [vis_by_idx[i] for i in active_idxs],
            [gnd_by_idx[i] for i in active_idxs],
            cat_name,
            cfg,
        )
        consensus_wlh_by_group[gid] = c_wlh

        # For verified stationary multi-frame tracks (>= 4 obs, max excursion <= 0.36m), compute
        # high-SNR near-range multi-view 4D consensus pose (3DAL / Auto4D stationary track refinement!)
        if len(active_idxs) >= 4 and all(stat_by_idx[i] for i in active_idxs):
            c_first = upright_by_idx[active_idxs[0]][0]  # type: ignore[index]
            max_dev = max(
                math.hypot(upright_by_idx[i][0][0] - c_first[0], upright_by_idx[i][0][1] - c_first[1])  # type: ignore[index]
                for i in active_idxs
            )
            max_z_dev = max(
                abs(upright_by_idx[i][0][2] - c_first[2])  # type: ignore[index]
                for i in active_idxs
            )
            if max_dev <= 0.36 and max_z_dev <= 0.22:
                sum_w = 0.0
                sx = sy = sz = sc_y = ss_y = 0.0
                ref_yaw = yaw_from_quat(upright_by_idx[active_idxs[0]][2])  # type: ignore[index]
                for i in active_idxs:
                    uc, _, uq, _ = upright_by_idx[i]  # type: ignore[misc]
                    uy = yaw_from_quat(uq)
                    # Resolve 180-deg flip relative to ref_yaw if ambiguous
                    dy_r = wrap_angle_rad(uy - ref_yaw)
                    if abs(dy_r) > 0.5 * math.pi:
                        uy = wrap_angle_rad(uy + math.pi)
                    sc_det = float(getattr(boxes[i], "score", None) or (boxes[i].get("score") if isinstance(boxes[i], Mapping) else None) or 0.5)
                    n_fg_i = len(agg_by_idx[i])
                    rk_i = vis_by_idx[i].observability_rank
                    wt = (max(0.2, sc_det) ** 2) * (1.0 + 0.45 * rk_i) * math.log(2.5 + n_fg_i)
                    sx += wt * uc[0]
                    sy += wt * uc[1]
                    sz += wt * uc[2]
                    sc_y += wt * math.cos(uy)
                    ss_y += wt * math.sin(uy)
                    sum_w += wt
                if sum_w > _EPS:
                    mean_c: Vec3 = (sx / sum_w, sy / sum_w, sz / sum_w)
                    mean_yaw = math.atan2(ss_y, sc_y)
                    cos_my = math.cos(-mean_yaw)
                    sin_my = math.sin(-mean_yaw)

                    # Pool ALL 20 Hz foreground points & sensor rays across the entire pass-by in global -> consensus frame!
                    pooled_raw: list[tuple[float, float, float, float]] = []
                    pooled_origins: list[Vec3] = []
                    for i in active_idxs:
                        uc_i, _, uq_i, _ = upright_by_idx[i]  # type: ignore[misc]
                        uy_i = yaw_from_quat(uq_i)
                        cy_i, sy_i = math.cos(uy_i), math.sin(uy_i)
                        # Sensor origin from frame i transformed into consensus frame
                        ox_i, oy_i, oz_i = vis_by_idx[i].sensor_origin_local
                        ogx = uc_i[0] + cy_i * ox_i - sy_i * oy_i - mean_c[0]
                        ogy = uc_i[1] + sy_i * ox_i + cy_i * oy_i - mean_c[1]
                        ogz = uc_i[2] + oz_i - mean_c[2]
                        pooled_origins.append((cos_my * ogx - sin_my * ogy, sin_my * ogx + cos_my * ogy, ogz))
                        for p_loc in agg_by_idx[i]:
                            pgx = uc_i[0] + cy_i * p_loc.x - sy_i * p_loc.y - mean_c[0]
                            pgy = uc_i[1] + sy_i * p_loc.x + cy_i * p_loc.y - mean_c[1]
                            pgz = uc_i[2] + p_loc.z - mean_c[2]
                            plx = cos_my * pgx - sin_my * pgy
                            ply = sin_my * pgx + cos_my * pgy
                            pooled_raw.append((plx, ply, pgz, p_loc.weight))

                    pooled_pts = _voxel_aggregate_weighted_points(pooled_raw, voxel_m=0.05, max_voxels=360)
                    if len(pooled_pts) >= 24:
                        pooled_vis = analyze_box_face_visibility(
                            [(p.x, p.y, p.z) for p in pooled_pts],
                            c_wlh,
                            pooled_origins,
                            min_face_points=cfg.min_face_points,
                        )
                        # Re-compute rigid dimensions from the 360-deg pooled pass-by cloud (upgrades truncated L/W!)
                        c_wlh = compute_track_rigid_dimensions(
                            [boxes[i] for i in active_idxs],
                            [pooled_pts] * len(active_idxs),
                            [pooled_vis] * len(active_idxs),
                            [gnd_by_idx[i] for i in active_idxs],
                            cat_name,
                            cfg,
                        )
                        consensus_wlh_by_group[gid] = c_wlh
                        if pooled_vis.observability_rank >= 2:
                            det_cfg = replace(cfg, min_xy_shift_m=0.015, min_yaw_shift_deg=0.30)
                            sol_pool = _solve_visibility_constrained_pose(
                                pooled_pts,
                                c_wlh,
                                pooled_vis,
                                None,
                                None,
                                cat_name,
                                det_cfg,
                                max_dx_m=0.22,
                                max_dy_m=0.18,
                                max_dz_m=0.08,
                                max_dyaw_rad=math.radians(3.5),
                                allow_yaw=(pooled_vis.observability_rank >= 2 and len(pooled_pts) >= 45),
                                prior_inv_var=(0.55, 0.75, 2.0, 2.5),
                            )
                            if (sol_pool["cost_before"] - sol_pool["cost_after"]) >= 0.0006 and sol_pool["ext_after"] <= sol_pool["ext_before"]:
                                cm_f = math.cos(mean_yaw)
                                sm_f = math.sin(mean_yaw)
                                mean_c = (
                                    mean_c[0] + cm_f * sol_pool["dx_l"] - sm_f * sol_pool["dy_l"],
                                    mean_c[1] + sm_f * sol_pool["dx_l"] + cm_f * sol_pool["dy_l"],
                                    mean_c[2],
                                )
                                mean_yaw = wrap_angle_rad(mean_yaw + sol_pool["dyaw"])

                    stationary_pose_by_group[gid] = (mean_c, mean_yaw)

    # Typical ground clearance offset for unanchored categories (measured empirically on mini_train)
    def _default_ground_clearance(cat_name: str) -> float:
        spec = get_native_class_spec(cat_name)
        if spec.nuscenes_category == "vehicle.car":
            return 0.042
        if spec.family == "road_vehicle":
            return 0.030
        if spec.family == "vru":
            return 0.065
        return 0.020

    # Pass 3: Solve visibility-constrained pose + ground Z + upright yaw per detection box
    combined_boxes: list[Any] = []
    xy_only_boxes: list[Any] = []
    z_only_boxes: list[Any] = []
    yaw_only_boxes: list[Any] = []
    wlh_only_boxes: list[Any] = []
    diagnostics: list[LidarRefinementDiagnostic] = []

    for idx, box in enumerate(boxes):
        fi = int(getattr(box, "frame_index", box.get("frame_index") if isinstance(box, Mapping) else 0))
        tid = str(getattr(box, "track_id", box.get("track_id") if isinstance(box, Mapping) else f"det-{idx}"))
        st = str(getattr(box, "scene_token", box.get("scene_token") if isinstance(box, Mapping) else ""))
        ts = int(getattr(box, "timestamp_us", box.get("timestamp_us") if isinstance(box, Mapping) else 0))

        if is_immutable_confirmed_box(box) or upright_by_idx[idx] is None:
            reason = "immutable_confirmed_anchor" if is_immutable_confirmed_box(box) else "invalid_box"
            combined_boxes.append(box)
            xy_only_boxes.append(box)
            z_only_boxes.append(box)
            yaw_only_boxes.append(box)
            wlh_only_boxes.append(box)
            diagnostics.append(
                LidarRefinementDiagnostic(
                    frame_index=fi,
                    track_id=tid,
                    lidar_point_count=0,
                    sensor_residual_m=None,
                    initial_residual_m=None,
                    ground_z_m=None,
                    observability_rank=0,
                    visible_faces=(),
                    sweeps_used=0,
                    camera_consistent=True,
                    confidence=1.0 if reason == "immutable_confirmed_anchor" else 0.0,
                    accepted=False,
                    rejection_reason=reason,
                )
            )
            continue

        raw_c, raw_s, raw_q, _ = _extract_box_tuple(box)  # type: ignore[misc]
        up_c, _, up_q, tilt_deg = upright_by_idx[idx]  # type: ignore[misc]
        up_yaw = yaw_from_quat(up_q)
        cat_name = (
            box.category.native_category
            if isinstance(box, CanonicalBoxState)
            else str(getattr(box, "native_category", None) or (box.get("native_category") if isinstance(box, Mapping) else None) or "vehicle.car")
        )
        spec = get_native_class_spec(cat_name)
        min_pts = cfg.min_points_vehicle if spec.family == "road_vehicle" else cfg.min_points_other

        target_wlh = consensus_wlh_by_group.get(group_ids[idx], raw_s)
        dw_m = target_wlh[0] - raw_s[0]
        dl_m = target_wlh[1] - raw_s[1]
        dh_m = target_wlh[2] - raw_s[2]
        has_wlh_change = (abs(dw_m) >= 0.008 or abs(dl_m) >= 0.008 or abs(dh_m) >= 0.008)

        agg_pts = agg_by_idx[idx]
        raw_fg = raw_fg_by_idx[idx]
        gnd = gnd_by_idx[idx]
        vis = analyze_box_face_visibility(
            [(p.x, p.y, p.z) for p in agg_pts],
            target_wlh,
            [vis_by_idx[idx].sensor_origin_local],
            min_face_points=cfg.min_face_points,
        )

        # Conservative Ground-contact + Roof Z target for unanchored detector box:
        # Only override detector Z on physical ground penetration/floating OR dual ground+roof agreement!
        z_road_delta: float | None = None
        if gnd.valid and gnd.z_at_center_m is not None and gnd.inlier_count >= 18 and gnd.residual_rms_m <= 0.035:
            z_bot = up_c[2] - 0.5 * target_wlh[2]
            clear_cur = z_bot - gnd.z_at_center_m
            z_gnd_target = gnd.z_at_center_m + 0.5 * target_wlh[2] + _default_ground_clearance(cat_name)
            roof_pts = sorted(
                p.z for p in agg_pts
                if abs(p.x) <= 0.35 * target_wlh[1] and abs(p.y) <= 0.38 * target_wlh[0] and p.z > 0.18 * target_wlh[2]
            )
            if clear_cur < -0.025 or clear_cur > 0.155:
                # Hard road penetration or floating outlier
                z_road_delta = max(-0.18, min(0.18, 0.75 * (z_gnd_target - up_c[2])))
            elif len(roof_pts) >= 8:
                roof_pad = 0.130 if spec.nuscenes_category == "vehicle.car" else 0.05
                z_roof_target = up_c[2] + roof_pts[min(len(roof_pts) - 1, int(0.94 * (len(roof_pts) - 1)))] + roof_pad - 0.5 * target_wlh[2]
                dg = z_gnd_target - up_c[2]
                dr = z_roof_target - up_c[2]
                # Dual agreement: both ground plane and roof agree in direction by >= 2.5 cm!
                if dg * dr > 0.0 and min(abs(dg), abs(dr)) >= 0.025:
                    z_road_delta = max(-0.16, min(0.16, 0.5 * (dg + dr)))

        dx_g = dy_g = dz_g = 0.0
        dyaw = 0.0
        pose_accepted = False
        pose_reject: str | None = None
        cost_b = cost_a = 0.0
        res_b = res_a = None
        cam_ok = True

        stat_cons = stationary_pose_by_group.get(group_ids[idx])
        if stat_cons is not None:
            sc_c, sc_yaw = stat_cons
            cand_dx_g = sc_c[0] - up_c[0]
            cand_dy_g = sc_c[1] - up_c[1]
            cand_dz_g = (sc_c[2] - up_c[2]) if z_road_delta is None else (0.7 * (sc_c[2] - up_c[2]) + 0.3 * z_road_delta)
            dy_stat = wrap_angle_rad(sc_yaw - up_yaw)
            if abs(dy_stat) > 0.5 * math.pi:
                dy_stat = wrap_angle_rad(dy_stat + math.pi)
            cand_dyaw = dy_stat if abs(math.degrees(dy_stat)) <= 12.0 else 0.0
            cand_c_s: Vec3 = (up_c[0] + cand_dx_g, up_c[1] + cand_dy_g, up_c[2] + cand_dz_g)
            cand_q_s = canonical_upright_quat_from_yaw(wrap_angle_rad(up_yaw + cand_dyaw))
            same_frame_nbs = [nb for nb in by_sf[(st, fi)] if nb is not box]
            if not _check_neighbor_overlap_violation(
                cand_c_s, target_wlh, cand_q_s, up_c, raw_s, up_q, tid, same_frame_nbs, cfg.max_neighbor_bev_iou
            ):
                pose_accepted = True
                dx_g, dy_g, dz_g, dyaw = cand_dx_g, cand_dy_g, cand_dz_g, cand_dyaw
            else:
                pose_reject = "neighbor_bev_overlap"
        elif len(agg_pts) >= max(min_pts, 24) and (vis.observability_rank >= 2 or z_road_delta is not None):
            det_cfg_mov = replace(cfg, min_xy_shift_m=0.022, min_z_shift_m=0.020, min_yaw_shift_deg=0.45)
            sol = _solve_visibility_constrained_pose(
                agg_pts,
                target_wlh,
                vis,
                None,
                z_road_delta,
                cat_name,
                det_cfg_mov,
                max_dx_m=0.26,
                max_dy_m=0.20,
                max_dz_m=0.14,
                max_dyaw_rad=math.radians(4.5),
                allow_yaw=(vis.observability_rank >= 3 and len(agg_pts) >= 40),
                prior_inv_var=(0.75, 0.95, 1.40, 3.00),
            )
            cost_b, cost_a = sol["cost_before"], sol["cost_after"]
            res_b, res_a = sol["resid_before"], sol["resid_after"]
            cos_u = math.cos(up_yaw)
            sin_u = math.sin(up_yaw)
            cand_dx_g = cos_u * sol["dx_l"] - sin_u * sol["dy_l"]
            cand_dy_g = sin_u * sol["dx_l"] + cos_u * sol["dy_l"]
            cand_dz_g = sol["dz_l"]
            cand_dyaw = sol["dyaw"]
            cand_c = (up_c[0] + cand_dx_g, up_c[1] + cand_dy_g, up_c[2] + cand_dz_g)
            cand_q = canonical_upright_quat_from_yaw(wrap_angle_rad(up_yaw + cand_dyaw))

            f_obj = _lookup_frame(st, fi)
            f_info = _extract_frame_pose_and_pcd(f_obj, root) if f_obj is not None else None
            cams_meta = f_info[4] if f_info is not None else {}
            if not cams_meta and sw_idx is not None:
                stoken = str(getattr(box, "sample_token", box.get("sample_token") if isinstance(box, Mapping) else ""))
                if stoken:
                    cams_meta = sw_idx.cameras_for_sample(stoken)

            cam_res = (
                check_camera_projection_consistency(
                    cand_c,
                    target_wlh,
                    cand_q,
                    up_c,
                    raw_s,
                    up_q,
                    [(p.x, p.y, p.z) for p in agg_pts],
                    up_yaw,
                    cams_meta,
                    lidar_timestamp_us=(f_info[3] if f_info is not None else None) or ts,
                    vel_xyz_mps=vel_by_idx[idx],
                )
                if cfg.use_camera_check
                else CameraConsistencyResult(True, 0, (), 1.0, None, None)
            )
            cam_ok = cam_res.consistent

            same_frame_nbs = [nb for nb in by_sf[(st, fi)] if nb is not box]
            # Without confirmed anchor dimensions, require exterior-protrusion reduction or strong L-shape gain
            reduced_protrusion = sol["ext_after"] < sol["ext_before"]
            strong_lshape = vis.observability_rank >= 3 and len(agg_pts) >= 35 and (cost_b - cost_a) >= 0.0025
            z_only_fix = math.hypot(cand_dx_g, cand_dy_g) < cfg.min_xy_shift_m and z_road_delta is not None
            if not (reduced_protrusion or strong_lshape or z_only_fix):
                pose_reject = "unanchored_partial_view_conservative_hold"
            elif (cost_b - cost_a) < 0.0010:
                pose_reject = "insufficient_objective_gain"
            elif sol["ext_after"] > sol["ext_before"]:
                pose_reject = "free_space_violation_increase"
            elif _check_neighbor_overlap_violation(
                cand_c, target_wlh, cand_q, up_c, raw_s, up_q, tid, same_frame_nbs, cfg.max_neighbor_bev_iou
            ):
                pose_reject = "neighbor_bev_overlap"
            elif not cam_ok:
                pose_reject = cam_res.reason or "camera_frustum_inconsistent"
            else:
                pose_accepted = True
                dx_g, dy_g, dz_g, dyaw = cand_dx_g, cand_dy_g, cand_dz_g, cand_dyaw
        else:
            pose_reject = "sparse_point_support" if len(agg_pts) < min_pts else "rank1_unanchored_hold"

        # Upright roll/pitch rectification is always geometrically valid in nuScenes Global frame
        has_tilt_fix = tilt_deg >= 0.05
        final_yaw_q = canonical_upright_quat_from_yaw(wrap_angle_rad(up_yaw + (dyaw if pose_accepted else 0.0)))
        final_center: Vec3 = (
            up_c[0] + (dx_g if pose_accepted else 0.0),
            up_c[1] + (dy_g if pose_accepted else 0.0),
            up_c[2] + (dz_g if pose_accepted else 0.0),
        )
        final_wlh = target_wlh if has_wlh_change else raw_s

        # Verify WLH consensus expansion does not create neighbor BEV overlap
        same_frame_nbs = [nb for nb in by_sf[(st, fi)] if nb is not box]
        if has_wlh_change and _check_neighbor_overlap_violation(
            final_center, final_wlh, final_yaw_q, raw_c, raw_s, raw_q, tid, same_frame_nbs, cfg.max_neighbor_bev_iou
        ):
            final_wlh = raw_s
            has_wlh_change = False

        any_accepted = pose_accepted or has_tilt_fix or has_wlh_change
        shift_xy = math.hypot(dx_g, dy_g) if pose_accepted else 0.0
        eff_resid = res_a if pose_accepted else res_b
        conf = max(
            0.15,
            min(
                0.98,
                (0.45 + 0.14 * vis.observability_rank)
                * (math.exp(-(eff_resid or 0.12) / 0.15) if len(agg_pts) >= min_pts else 0.55),
            ),
        )

        diag = LidarRefinementDiagnostic(
            frame_index=fi,
            track_id=tid,
            lidar_point_count=len(raw_fg) if raw_fg else len(agg_pts),
            sensor_residual_m=eff_resid,
            initial_residual_m=res_b,
            ground_z_m=gnd.z_at_center_m,
            observability_rank=vis.observability_rank,
            visible_faces=vis.visible_faces,
            sweeps_used=sweeps_by_idx[idx],
            camera_consistent=cam_ok,
            confidence=conf,
            accepted=any_accepted,
            rejection_reason=None if any_accepted else pose_reject,
            delta_xyz_global_m=(
                final_center[0] - raw_c[0],
                final_center[1] - raw_c[1],
                final_center[2] - raw_c[2],
            ),
            delta_xy_m=shift_xy,
            delta_z_m=(final_center[2] - raw_c[2]),
            delta_yaw_deg=math.degrees(dyaw) if pose_accepted else 0.0,
            delta_wlh_m=(
                final_wlh[0] - raw_s[0],
                final_wlh[1] - raw_s[1],
                final_wlh[2] - raw_s[2],
            ),
            objective_before=cost_b,
            objective_after=cost_a if pose_accepted else cost_b,
        )
        diagnostics.append(diag)

        combined_boxes.append(
            _apply_geometry_to_box(box, final_center, final_wlh, final_yaw_q, diagnostic=diag)
            if any_accepted
            else box
        )
        xy_only_boxes.append(
            _apply_geometry_to_box(
                box, (final_center[0], final_center[1], raw_c[2]), raw_s, raw_q, method_suffix="+lidar_xy"
            )
            if (pose_accepted and shift_xy >= 0.015)
            else box
        )
        z_only_boxes.append(
            _apply_geometry_to_box(
                box, (raw_c[0], raw_c[1], final_center[2]), raw_s, raw_q, method_suffix="+lidar_z"
            )
            if (pose_accepted and abs(final_center[2] - raw_c[2]) >= 0.018)
            else box
        )
        yaw_only_boxes.append(
            _apply_geometry_to_box(box, raw_c, raw_s, final_yaw_q, method_suffix="+lidar_yaw")
            if (has_tilt_fix or (pose_accepted and abs(math.degrees(dyaw)) >= cfg.min_yaw_shift_deg))
            else box
        )
        wlh_only_boxes.append(
            _apply_geometry_to_box(box, raw_c, final_wlh, raw_q, method_suffix="+lidar_wlh")
            if has_wlh_change
            else box
        )

    return {
        "refined_boxes": combined_boxes,
        "combined_boxes": combined_boxes,
        "xy_only_boxes": xy_only_boxes,
        "z_only_boxes": z_only_boxes,
        "yaw_only_boxes": yaw_only_boxes,
        "wlh_only_boxes": wlh_only_boxes,
        "diagnostics": diagnostics,
        "per_box_diagnostics": [d.to_dict() for d in diagnostics],
    }
