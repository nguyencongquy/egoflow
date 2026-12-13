"""Causal kinematic motion models, 6-mode IMM filter, uncertainty estimation, and adaptive horizon stopping.

Pure Python >=3.10 standard-library implementation (`dependencies = []`).
Strictly causal: every state estimator and forward rollout consumes ONLY confirmed AnchorBoxes
and optional causal prelabel/sensor observations at `timestamp_us <= cutoff_timestamp_us`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
import math
from typing import Any

from n1_02b.contract import (
    AnchorBox,
    InvalidSegmentError,
    ProposalBox,
    QuatWXYZ,
    TargetQuery,
    Vec3,
    quat_from_yaw,
    quat_mul,
    quat_normalize,
    quat_rotate_vec,
    validate_anchor_box,
    wrap_angle_rad,
    yaw_from_quat,
)
from n1_02b import taxonomy as _taxonomy

_US_TO_S: float = 1_000_000.0
_MIN_DT_S: float = 1e-3
_MAX_GAP_S: float = 6.0
_STUDIO_GATED_MIN_SPEED_MPS: float = 0.15
_SINC_TAYLOR_RAD: float = 1e-4
_MIN_HEADING_XY_NORM: float = 1e-6
_TAU_IOU_095: float = 2.0 * (1.0 - 0.95) / (1.0 + 0.95)  # 2 / 39 ~= 0.05128205128205128

IMM_MODES: tuple[str, ...] = (
    "stationary",
    "cv",
    "ca",
    "ctrv",
    "ctra",
    "ackermann",
)

SUPPORTED_MOTION_MODELS: tuple[str, ...] = (
    "hold",
    "studio_gated_cv",
    "stationary",
    "cv",
    "cv_3d",
    "ca",
    "ctrv",
    "ctra",
    "ackermann",
    "c11_ctrv_2a",
    "c11_short_history_3a",
    "phase_c_extrap",
    "imm",
    "imm_adaptive",
    "auto",
    "adaptive",
)

# 4-point Gauss-Legendre quadrature nodes and weights on [0, 1]
_GL4_NODES: tuple[float, float, float, float] = (
    0.06943184420297371,
    0.33000947820757187,
    0.6699905217924281,
    0.9305681557970263,
)
_GL4_WEIGHTS: tuple[float, float, float, float] = (
    0.17392742256872693,
    0.3260725774312731,
    0.3260725774312731,
    0.17392742256872693,
)

Mat6x6 = tuple[
    tuple[float, float, float, float, float, float],
    tuple[float, float, float, float, float, float],
    tuple[float, float, float, float, float, float],
    tuple[float, float, float, float, float, float],
    tuple[float, float, float, float, float, float],
    tuple[float, float, float, float, float, float],
]


def _is_finite_real(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def sinc_rad(x: float) -> float:
    """Smooth unnormalized sin(x)/x in radians with 4th-order Taylor continuation near 0."""
    xf = float(x)
    if abs(xf) < _SINC_TAYLOR_RAD:
        x2 = xf * xf
        return 1.0 - (x2 / 6.0) * (1.0 - x2 / 20.0)
    return math.sin(xf) / xf


def _normal_cdf(z: float) -> float:
    """Standard Gaussian CDF Phi(z) in pure stdlib via math.erf."""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def _extract_planar_yaw(q_wxyz: Sequence[float]) -> float | None:
    hx, hy, _ = quat_rotate_vec(q_wxyz, (1.0, 0.0, 0.0))
    if math.hypot(hx, hy) < _MIN_HEADING_XY_NORM:
        return None
    return math.atan2(hy, hx)


def _apply_yaw_delta(base_rot_wxyz: QuatWXYZ, dyaw_rad: float) -> QuatWXYZ:
    """Apply pure global-Z yaw rotation delta while preserving normalized rotation."""
    if abs(dyaw_rad) <= 1e-12:
        return quat_normalize(base_rot_wxyz)
    return quat_normalize(quat_mul(quat_from_yaw(dyaw_rad), quat_normalize(base_rot_wxyz)))


def _upright_quat_from_yaw(yaw_rad: float) -> QuatWXYZ:
    q = quat_from_yaw(yaw_rad)
    if q[0] < 0.0:
        return (-q[0], -q[1], -q[2], -q[3])
    return q


# ---------------------------------------------------------------------------
# Pure-stdlib 6x6 and 4x4 matrix operations
# ---------------------------------------------------------------------------


def _diag_6x6(d0: float, d1: float, d2: float, d3: float, d4: float, d5: float) -> list[list[float]]:
    m = [[0.0] * 6 for _ in range(6)]
    m[0][0] = float(d0)
    m[1][1] = float(d1)
    m[2][2] = float(d2)
    m[3][3] = float(d3)
    m[4][4] = float(d4)
    m[5][5] = float(d5)
    return m


def _to_mat6x6_tuple(m: Sequence[Sequence[float]]) -> Mat6x6:
    return (
        (float(m[0][0]), float(m[0][1]), float(m[0][2]), float(m[0][3]), float(m[0][4]), float(m[0][5])),
        (float(m[1][0]), float(m[1][1]), float(m[1][2]), float(m[1][3]), float(m[1][4]), float(m[1][5])),
        (float(m[2][0]), float(m[2][1]), float(m[2][2]), float(m[2][3]), float(m[2][4]), float(m[2][5])),
        (float(m[3][0]), float(m[3][1]), float(m[3][2]), float(m[3][3]), float(m[3][4]), float(m[3][5])),
        (float(m[4][0]), float(m[4][1]), float(m[4][2]), float(m[4][3]), float(m[4][4]), float(m[4][5])),
        (float(m[5][0]), float(m[5][1]), float(m[5][2]), float(m[5][3]), float(m[5][4]), float(m[5][5])),
    )


def _symmetrize_6x6(m: list[list[float]], floor_diag: float = 1e-10) -> list[list[float]]:
    out = [[0.0] * 6 for _ in range(6)]
    for i in range(6):
        for j in range(6):
            val = 0.5 * (m[i][j] + m[j][i])
            if not math.isfinite(val):
                val = floor_diag if i == j else 0.0
            out[i][j] = val
        if out[i][i] < floor_diag:
            out[i][i] = floor_diag
    return out


def _propagate_cov_6x6(
    F: Sequence[Sequence[float]],
    P: Sequence[Sequence[float]],
    Q: Sequence[Sequence[float]],
) -> list[list[float]]:
    """Compute F @ P @ F^T + Q for 6x6 matrices."""
    fp = [[0.0] * 6 for _ in range(6)]
    for i in range(6):
        fi = F[i]
        for j in range(6):
            s = 0.0
            for k in range(6):
                s += fi[k] * P[k][j]
            fp[i][j] = s
    out = [[0.0] * 6 for _ in range(6)]
    for i in range(6):
        fpi = fp[i]
        for j in range(6):
            fj = F[j]
            s = Q[i][j]
            for k in range(6):
                s += fpi[k] * fj[k]
            out[i][j] = s
    return _symmetrize_6x6(out)


def _inv_and_logdet_4x4(S_in: Sequence[Sequence[float]]) -> tuple[list[list[float]], float]:
    """Invert 4x4 innovation covariance S with Tikhonov regularization and return (S_inv, log|S|)."""
    a = [[float(S_in[i][j]) + (1e-8 if i == j else 0.0) for j in range(4)] for i in range(4)]
    inv = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    logdet = 0.0
    for col in range(4):
        piv_row = max(range(col, 4), key=lambda r: abs(a[r][col]))
        piv = a[piv_row][col]
        if abs(piv) < 1e-12:
            # Fallback to diagonal approximation if nearly singular
            d_inv = [[0.0] * 4 for _ in range(4)]
            ld = 0.0
            for k in range(4):
                dk = max(1e-8, float(S_in[k][k]))
                d_inv[k][k] = 1.0 / dk
                ld += math.log(dk)
            return d_inv, ld
        if piv_row != col:
            a[col], a[piv_row] = a[piv_row], a[col]
            inv[col], inv[piv_row] = inv[piv_row], inv[col]
        piv = a[col][col]
        logdet += math.log(abs(piv))
        inv_piv = 1.0 / piv
        for j in range(4):
            a[col][j] *= inv_piv
            inv[col][j] *= inv_piv
        for r in range(4):
            if r == col:
                continue
            factor = a[r][col]
            if factor != 0.0:
                for j in range(4):
                    a[r][j] -= factor * a[col][j]
                    inv[r][j] -= factor * inv[col][j]
    return inv, logdet


# ---------------------------------------------------------------------------
# Data contracts & Configurations
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CausalObservation:
    """Optional auxiliary prelabel or sensor track observation strictly <= cutoff_timestamp_us."""

    timestamp_us: int
    center_xyz: Vec3
    size_wlh: Vec3
    rotation_wxyz: QuatWXYZ
    frame_index: int | None = None
    sample_token: str | None = None
    confidence: float = 0.65
    velocity_xy: tuple[float, float] | None = None
    source: str = "prelabel"


@dataclass(frozen=True)
class ClassKinematicPrior:
    """Category-specific physical limits, bicycle geometry, and IMM prior mode weights."""

    category_name: str
    family: str
    is_two_wheeler: bool
    is_holonomic_vru: bool
    max_speed_mps: float
    max_accel_mps2: float
    max_decel_mps2: float
    max_centripetal_accel_mps2: float
    max_yaw_rate_deg_s: float
    max_steer_deg: float
    wheelbase_ratio: float
    rear_axle_ratio: float
    prior_mode_probs: tuple[float, float, float, float, float, float]


@dataclass(frozen=True)
class MotionModelConfig:
    """Configuration parameters for WP3 causal motion estimation, IMM, and adaptive stopping."""

    min_anchor_dt_s: float = _MIN_DT_S
    max_anchor_gap_s: float = _MAX_GAP_S
    max_history_anchors: int = 8
    # Z-slope grade bounds
    max_road_grade_ratio: float = 0.15
    min_road_grade_abs_mps: float = 0.10
    # Cadence-gated acceleration (>=1.5s span cures C11 -6.56pp dense-step drop!)
    min_accel_span_s: float = 1.45
    accel_deadzone_mps2: float = 0.55
    min_accel_r2: float = 0.65
    accel_gain: float = 0.65
    accel_decay_tau_s: float = 1.35
    # Turn-rate & C-Turn convexity bounds
    min_turn_disp_m: float = 0.10
    gentle_yaw_cont_max_deg_s: float = 10.0
    yaw_decay_onset_s: float = 1.50
    yaw_decay_tau_s: float = 2.00
    # Stationary jitter consensus envelope
    stationary_osc_step_m: float = 0.06
    stationary_env_base_m: float = 0.10
    # Adaptive horizon stopping threshold on analytical P(IoU >= 0.95)
    stop_prob_iou_095_threshold: float = 0.50
    review_prob_iou_095_threshold: float = 0.75
    halt_propagation_on_adaptive_stop: bool = False
    # Priority 1 (Wave 4A): causal empirical anchor-noise estimation & noise-aware denoising.
    # Purely causal from the observed anchor history (no oracle/human flags). When the history is
    # verified clean (sub-3mm / sub-0.08deg residuals, e.g. LiDAR-snapped or interpolated anchors),
    # the Wave 3 kinematics are used bit-exactly; when ~1-2cm human click noise is detected, velocity /
    # yaw-rate / vertical-rate are re-estimated by adaptive-window WLS with SNR gates and Wiener shrinkage,
    # and stationary objects are held at the multi-anchor consensus pose (1/N variance reduction).
    noise_aware_denoise: bool = True
    noise_detect_xy_m: float = 0.003
    noise_detect_z_m: float = 0.003
    noise_detect_yaw_deg: float = 0.08
    noise_snr_v_gate: float = 2.6
    noise_snr_z_gate: float = 2.6
    noise_snr_yaw_gate: float = 2.8
    noise_wiener_scale: float = 0.65
    noise_lateral_snr_gate: float = 2.4
    noise_stationary_radius_mult: float = 3.2
    noise_stationary_max_radius_m: float = 0.10
    noise_n2_xy_floor_m: float = 0.012
    noise_n2_z_floor_m: float = 0.010
    noise_n2_yaw_floor_deg: float = 0.32
    # Human click-box noise always carries angular jitter (0.1-0.5 deg). XY-only residuals on an
    # angularly clean history are genuine 20 Hz maneuvering, not click noise: demanding angular
    # evidence keeps exact/oracle kinematics bit-exact while still denoising human-drawn anchors.
    noise_require_yaw_evidence: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_MOTION_MODEL_CONFIG = MotionModelConfig()


@dataclass(frozen=True)
class ObservationQualityReport:
    """Causal observation history quality assessment at cutoff_timestamp_us."""

    n_confirmed_anchors: int
    n_auxiliary_observations: int
    history_span_s: float
    latest_dt_s: float
    cadence_regularity: float
    jitter_residual_m: float
    mode_entropy_norm: float
    quality_score: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ForwardHorizonDiagnostic:
    """Per-horizon uncertainty, mode probabilities, 6x6 state covariance, and stopping metadata."""

    horizon_idx: int
    frame_index: int
    sample_token: str
    timestamp_us: int
    horizon_s: float
    method_used: str
    dominant_mode: str
    mode_probabilities: dict[str, float]
    state_xyz_yaw_v_omega: tuple[float, float, float, float, float, float]
    accel_lon_mps2: float
    vz_mps: float
    covariance_6x6: Mat6x6
    sigma_pos_m: float
    sigma_lon_m: float
    sigma_lat_m: float
    sigma_z_m: float
    sigma_yaw_rad: float
    sigma_yaw_deg: float
    footprint_norm_uncertainty: float
    p_iou_ge_095: float
    observation_quality_score: float
    adaptive_stopped: bool
    needs_review: bool
    sensor_assist_info: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["covariance_6x6"] = [list(row) for row in self.covariance_6x6]
        return d


@dataclass(frozen=True)
class ForwardPredictionResult:
    """Structured output of WP3 forward prediction with proposals, uncertainty, and stop index."""

    proposals: list[ProposalBox]
    diagnostics: list[ForwardHorizonDiagnostic]
    observation_quality: ObservationQualityReport
    recommended_stop_horizon_idx: int
    recommended_stop_horizon_s: float
    branch: str = "forward"
    cutoff_timestamp_us: int = 0
    category_family: str = "road_vehicle"


def resolve_class_kinematic_prior(category_name: str | None) -> ClassKinematicPrior:
    """Resolve physical motion limits, bicycle geometry, and IMM priors from taxonomy."""
    cat = (category_name or "vehicle.car").strip()
    family = "road_vehicle"
    max_speed = 38.0

    spec = None
    getter_native = getattr(_taxonomy, "NATIVE_CATEGORY_SPECS", None)
    if isinstance(getter_native, Mapping) and cat in getter_native:
        spec = getter_native[cat]
    elif hasattr(_taxonomy, "CLASS_BY_NAME") and cat in _taxonomy.CLASS_BY_NAME:
        spec = _taxonomy.CLASS_BY_NAME[cat]
    else:
        cl = cat.lower()
        if any(k in cl for k in ("pedestrian", "human", "animal", "stroller", "wheelchair")):
            family = "vru"
            max_speed = 8.5
        elif any(k in cl for k in ("bicycle", "motorcycle")):
            family = "vru"
            max_speed = 25.0 if "motorcycle" in cl else 15.0
        elif any(k in cl for k in ("barrier", "cone", "trafficcone", "debris", "rack", "pushable")):
            family = "stationary"
            max_speed = 2.5

    if spec is not None:
        family = str(getattr(spec, "family", family))
        max_speed = float(getattr(spec, "max_speed_mps", max_speed))

    cl = cat.lower()
    is_two_wheeler = any(k in cl for k in ("bicycle", "motorcycle")) and "rack" not in cl
    is_holonomic_vru = (family == "vru") and (not is_two_wheeler)
    is_heavy = any(k in cl for k in ("truck", "bus", "trailer", "construction"))

    if family == "stationary":
        return ClassKinematicPrior(
            category_name=cat,
            family="stationary",
            is_two_wheeler=False,
            is_holonomic_vru=False,
            max_speed_mps=max(2.0, max_speed),
            max_accel_mps2=1.5,
            max_decel_mps2=2.0,
            max_centripetal_accel_mps2=2.0,
            max_yaw_rate_deg_s=25.0,
            max_steer_deg=15.0,
            wheelbase_ratio=0.0,
            rear_axle_ratio=0.0,
            # (stationary, cv, ca, ctrv, ctra, ackermann)
            prior_mode_probs=(0.45, 0.43, 0.03, 0.06, 0.02, 0.01),
        )
    if is_holonomic_vru:
        return ClassKinematicPrior(
            category_name=cat,
            family="vru",
            is_two_wheeler=False,
            is_holonomic_vru=True,
            max_speed_mps=max(4.5, max_speed),
            max_accel_mps2=3.0,
            max_decel_mps2=3.5,
            max_centripetal_accel_mps2=3.8,
            max_yaw_rate_deg_s=90.0,
            max_steer_deg=0.0,
            wheelbase_ratio=0.0,
            rear_axle_ratio=0.0,
            prior_mode_probs=(0.20, 0.45, 0.08, 0.21, 0.05, 0.01),
        )
    if is_two_wheeler:
        return ClassKinematicPrior(
            category_name=cat,
            family="vru",
            is_two_wheeler=True,
            is_holonomic_vru=False,
            max_speed_mps=max(15.0, max_speed),
            max_accel_mps2=4.0,
            max_decel_mps2=5.5,
            max_centripetal_accel_mps2=6.5,
            max_yaw_rate_deg_s=55.0,
            max_steer_deg=34.0,
            wheelbase_ratio=0.68,
            rear_axle_ratio=0.24,
            prior_mode_probs=(0.16, 0.34, 0.08, 0.17, 0.06, 0.19),
        )
    if is_heavy:
        return ClassKinematicPrior(
            category_name=cat,
            family="road_vehicle",
            is_two_wheeler=False,
            is_holonomic_vru=False,
            max_speed_mps=max(25.0, max_speed),
            max_accel_mps2=2.8,
            max_decel_mps2=4.5,
            max_centripetal_accel_mps2=4.8,
            max_yaw_rate_deg_s=35.0,
            max_steer_deg=30.0,
            wheelbase_ratio=0.66,
            rear_axle_ratio=0.31,
            prior_mode_probs=(0.18, 0.33, 0.09, 0.15, 0.06, 0.19),
        )
    return ClassKinematicPrior(
        category_name=cat,
        family="road_vehicle",
        is_two_wheeler=False,
        is_holonomic_vru=False,
        max_speed_mps=max(30.0, max_speed),
        max_accel_mps2=4.2,
        max_decel_mps2=6.0,
        max_centripetal_accel_mps2=7.5,
        max_yaw_rate_deg_s=45.0,
        max_steer_deg=36.0,
        wheelbase_ratio=0.62,
        rear_axle_ratio=0.28,
        prior_mode_probs=(0.18, 0.32, 0.09, 0.16, 0.06, 0.19),
    )


# ---------------------------------------------------------------------------
# Strict Causal Wall Validator & History Filtering
# ---------------------------------------------------------------------------


def filter_causal_anchors(
    anchors: Sequence[AnchorBox],
    cutoff_timestamp_us: int,
) -> list[AnchorBox]:
    """Return strictly <= cutoff_timestamp_us confirmed AnchorBoxes without reading post-cutoff geometry."""
    if isinstance(cutoff_timestamp_us, bool) or not isinstance(cutoff_timestamp_us, int):
        raise InvalidSegmentError("invalid_cutoff_timestamp", f"cutoff_timestamp_us={cutoff_timestamp_us!r}")
    kept: list[AnchorBox] = []
    for a in anchors:
        if isinstance(a, AnchorBox) and not isinstance(a.timestamp_us, bool) and isinstance(a.timestamp_us, int):
            if a.timestamp_us <= cutoff_timestamp_us:
                kept.append(a)
    kept.sort(key=lambda b: b.timestamp_us)
    return kept


def _filter_and_validate_auxiliary_observations(
    causal_observations: Sequence[CausalObservation | Mapping[str, Any]] | None,
    effective_cutoff_us: int,
) -> list[CausalObservation]:
    """Hard causal firewall on auxiliary observations: drops `timestamp_us > effective_cutoff_us`
    BEFORE inspecting any coordinate/geometry field so corrupting future frames yields 0.0 bitwise diff.
    """
    if not causal_observations:
        return []
    valid: list[CausalObservation] = []
    for item in causal_observations:
        if isinstance(item, Mapping):
            ts = item.get("timestamp_us")
            if isinstance(ts, bool) or not isinstance(ts, int) or ts > effective_cutoff_us:
                continue
            c = item.get("center_xyz")
            s = item.get("size_wlh")
            r = item.get("rotation_wxyz")
            if (
                not isinstance(c, Sequence)
                or len(c) != 3
                or not all(_is_finite_real(v) for v in c)
                or not isinstance(s, Sequence)
                or len(s) != 3
                or not all(_is_finite_real(v) and float(v) > 0.0 for v in s)
                or not isinstance(r, Sequence)
                or len(r) != 4
                or not all(_is_finite_real(v) for v in r)
            ):
                continue
            vxy_raw = item.get("velocity_xy")
            vxy = (
                (float(vxy_raw[0]), float(vxy_raw[1]))
                if isinstance(vxy_raw, Sequence)
                and len(vxy_raw) >= 2
                and _is_finite_real(vxy_raw[0])
                and _is_finite_real(vxy_raw[1])
                else None
            )
            valid.append(
                CausalObservation(
                    timestamp_us=ts,
                    center_xyz=(float(c[0]), float(c[1]), float(c[2])),
                    size_wlh=(float(s[0]), float(s[1]), float(s[2])),
                    rotation_wxyz=quat_normalize(r),
                    frame_index=int(item["frame_index"]) if item.get("frame_index") is not None else None,
                    sample_token=str(item["sample_token"]) if item.get("sample_token") is not None else None,
                    confidence=float(item.get("confidence", 0.65)),
                    velocity_xy=vxy,
                    source=str(item.get("source", "prelabel")),
                )
            )
        elif isinstance(item, CausalObservation):
            ts = item.timestamp_us
            if isinstance(ts, bool) or not isinstance(ts, int) or ts > effective_cutoff_us:
                continue
            if not all(_is_finite_real(v) for v in item.center_xyz):
                continue
            if not all(_is_finite_real(v) and float(v) > 0.0 for v in item.size_wlh):
                continue
            valid.append(
                CausalObservation(
                    timestamp_us=ts,
                    center_xyz=(float(item.center_xyz[0]), float(item.center_xyz[1]), float(item.center_xyz[2])),
                    size_wlh=(float(item.size_wlh[0]), float(item.size_wlh[1]), float(item.size_wlh[2])),
                    rotation_wxyz=quat_normalize(item.rotation_wxyz),
                    frame_index=item.frame_index,
                    sample_token=item.sample_token,
                    confidence=max(0.0, min(1.0, float(item.confidence))),
                    velocity_xy=item.velocity_xy,
                    source=item.source,
                )
            )
    valid.sort(key=lambda o: o.timestamp_us)
    return valid


def validate_strict_causal_inputs(
    anchors: Sequence[AnchorBox],
    targets: Sequence[TargetQuery],
    method: str,
    cutoff_timestamp_us: int | None,
) -> tuple[AnchorBox, AnchorBox | None, int]:
    """Validate strict causal forward contract; raises InvalidSegmentError on any violation."""
    if not isinstance(method, str) or method not in SUPPORTED_MOTION_MODELS:
        raise InvalidSegmentError("unsupported_method", f"method={method!r}")
    if isinstance(anchors, (str, bytes)) or not isinstance(anchors, Sequence):
        raise InvalidSegmentError("invalid_anchor_type", f"anchors={type(anchors).__name__}")
    if isinstance(targets, (str, bytes)) or not isinstance(targets, Sequence):
        raise InvalidSegmentError("invalid_target_type", f"targets={type(targets).__name__}")
    if not anchors:
        raise InvalidSegmentError("empty_anchors", "at least one confirmed anchor is required")

    if cutoff_timestamp_us is not None and (
        isinstance(cutoff_timestamp_us, bool) or not isinstance(cutoff_timestamp_us, int)
    ):
        raise InvalidSegmentError(
            "invalid_cutoff_timestamp",
            f"cutoff_timestamp_us={cutoff_timestamp_us!r}",
        )

    for idx, anchor in enumerate(anchors):
        if isinstance(anchor, ProposalBox):
            raise InvalidSegmentError(
                "proposal_not_confirmed_anchor",
                f"anchor[{idx}] is ProposalBox(branch={anchor.branch}, frame={anchor.frame_index})",
            )
        if hasattr(anchor, "annotation_token") or hasattr(anchor, "num_lidar_pts") or hasattr(anchor, "gt_box"):
            raise InvalidSegmentError(
                "gt_leakage_rejected",
                f"anchor[{idx}] exposes ground-truth annotation attributes",
            )
        if not isinstance(anchor, AnchorBox):
            raise InvalidSegmentError(
                "invalid_anchor_type",
                f"anchor[{idx}] expected AnchorBox, got {type(anchor).__name__}",
            )
        validate_anchor_box(anchor)

    ref_scene = anchors[0].scene_token
    ref_track = anchors[0].track_id

    for idx, anchor in enumerate(anchors):
        if anchor.scene_token != ref_scene:
            raise InvalidSegmentError(
                "mismatched_scene",
                f"expected={ref_scene!r} got={anchor.scene_token!r} at anchor[{idx}]",
            )
        if anchor.track_id != ref_track:
            raise InvalidSegmentError(
                "mismatched_track_id",
                f"expected={ref_track!r} got={anchor.track_id!r} at anchor[{idx}]",
            )
        if cutoff_timestamp_us is not None and anchor.timestamp_us > cutoff_timestamp_us:
            raise InvalidSegmentError(
                "anchor_after_cutoff",
                f"anchor.timestamp_us={anchor.timestamp_us} > cutoff={cutoff_timestamp_us}",
            )
        if idx > 0:
            prev_ts = anchors[idx - 1].timestamp_us
            if anchor.timestamp_us == prev_ts:
                raise InvalidSegmentError(
                    "duplicate_anchor_timestamp",
                    f"timestamp_us={anchor.timestamp_us}",
                )
            if anchor.timestamp_us < prev_ts:
                raise InvalidSegmentError(
                    "unsorted_anchor_timestamps",
                    f"prev={prev_ts} curr={anchor.timestamp_us}",
                )

    last = anchors[-1]
    prev = anchors[-2] if len(anchors) >= 2 else None
    effective_cutoff = cutoff_timestamp_us if cutoff_timestamp_us is not None else last.timestamp_us

    for idx, target in enumerate(targets):
        if (
            hasattr(target, "annotation_token")
            or hasattr(target, "num_lidar_pts")
            or hasattr(target, "center_xyz")
            or hasattr(target, "gt_box")
        ):
            raise InvalidSegmentError(
                "gt_leakage_rejected",
                f"target[{idx}] exposes geometry or ground-truth fields",
            )
        if not isinstance(target, TargetQuery):
            raise InvalidSegmentError(
                "invalid_target_type",
                f"target[{idx}] expected TargetQuery, got {type(target).__name__}",
            )
        if target.scene_token != ref_scene:
            raise InvalidSegmentError(
                "mismatched_scene",
                f"expected={ref_scene!r} got={target.scene_token!r} at target[{idx}]",
            )
        if target.track_id != ref_track:
            raise InvalidSegmentError(
                "mismatched_track_id",
                f"expected={ref_track!r} got={target.track_id!r} at target[{idx}]",
            )
        if isinstance(target.timestamp_us, bool) or not isinstance(target.timestamp_us, int):
            raise InvalidSegmentError(
                "invalid_target_timestamp",
                f"target[{idx}].timestamp_us={target.timestamp_us!r}",
            )
        if target.timestamp_us <= last.timestamp_us:
            raise InvalidSegmentError(
                "target_not_after_last_anchor",
                f"target.timestamp_us={target.timestamp_us} <= last={last.timestamp_us}",
            )
        if cutoff_timestamp_us is not None and target.timestamp_us <= cutoff_timestamp_us:
            raise InvalidSegmentError(
                "target_not_after_cutoff",
                f"target.timestamp_us={target.timestamp_us} <= cutoff={cutoff_timestamp_us}",
            )

    return last, prev, effective_cutoff


# ---------------------------------------------------------------------------
# Causal Kinematic Feature & History Summary Extraction
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _CausalKinematicsSummary:
    used_anchors: tuple[AnchorBox, ...]
    anchor_sample_tokens: tuple[str, ...]
    anchor_frame_indices: tuple[int, ...]
    latest_dt_s: float | None
    history_span_s: float
    cadence_regularity: float
    jitter_residual_m: float
    is_oscillating_jitter: bool
    is_within_stationary_envelope: bool
    consensus_xyz: Vec3
    consensus_wlh: Vec3
    consensus_yaw: float
    last_xyz: Vec3
    last_wlh: Vec3
    last_rot: QuatWXYZ
    last_yaw: float
    vx_mps: float
    vy_mps: float
    v_xy_mps: float
    vz_damped_mps: float
    chord_yaw: float
    dyaw_latest_rad: float
    omega_rps: float
    is_convex_c_turn: bool
    accel_lon_mps2: float
    accel_r2: float
    rear_axle_lr_m: float
    wheelbase_m: float
    rear_v_mps: float
    rear_chord_yaw: float
    rear_is_convex_c_turn: bool
    ackermann_kappa_inv_m: float
    has_aux_velocity: bool
    # Priority 1 causal noise-aware fields (defaults reproduce Wave 3 behavior bit-exactly)
    noise_sigma_xy_m: float = 0.0
    noise_sigma_z_m: float = 0.0
    noise_sigma_yaw_rad: float = 0.0
    is_verified_clean: bool = True
    noise_denoised: bool = False
    noise_sigma_v_mps: float = 0.0
    noise_sigma_omega_rps: float = 0.0
    noise_pose_sigma_xy_m: float = 0.0
    noise_pose_sigma_yaw_rad: float = 0.0
    stationary_vz_mps: float = 0.0


def _median_float(vals: Sequence[float]) -> float:
    s = sorted(float(v) for v in vals)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return 0.5 * (s[mid - 1] + s[mid])


def _extract_causal_kinematics_raw(
    anchors: Sequence[AnchorBox],
    aux_obs: Sequence[CausalObservation],
    prior: ClassKinematicPrior,
    cfg: MotionModelConfig,
) -> _CausalKinematicsSummary:
    last = anchors[-1]
    last_xyz = (float(last.center_xyz[0]), float(last.center_xyz[1]), float(last.center_xyz[2]))
    last_wlh = (float(last.size_wlh[0]), float(last.size_wlh[1]), float(last.size_wlh[2]))
    last_rot = quat_normalize(last.rotation_wxyz)
    y_opt = _extract_planar_yaw(last_rot)
    last_yaw = y_opt if y_opt is not None else float(yaw_from_quat(last_rot))

    # Extract contiguous recent confirmed anchor chain without huge stale gaps
    chain_rev: list[AnchorBox] = [last]
    min_idx = max(0, len(anchors) - cfg.max_history_anchors)
    for idx in range(len(anchors) - 1, min_idx, -1):
        a_new = anchors[idx]
        a_old = anchors[idx - 1]
        dt_i = (a_new.timestamp_us - a_old.timestamp_us) / _US_TO_S
        if dt_i < cfg.min_anchor_dt_s or dt_i > cfg.max_anchor_gap_s:
            break
        d_i = math.hypot(
            float(a_new.center_xyz[0]) - float(a_old.center_xyz[0]),
            float(a_new.center_xyz[1]) - float(a_old.center_xyz[1]),
        )
        if d_i / dt_i > prior.max_speed_mps * 1.35:
            break
        chain_rev.append(a_old)
    used = tuple(reversed(chain_rev))

    W, L, _H = last_wlh
    lr = prior.rear_axle_ratio * L
    l_wb = max(0.35, prior.wheelbase_ratio * L) if prior.wheelbase_ratio > 0.0 else 0.0

    # Consensus WLH (rigid classes use median across recent confirmed anchors; non-rigid use latest)
    if len(used) >= 3 and not prior.is_holonomic_vru:
        cons_wlh: Vec3 = (
            _median_float([a.size_wlh[0] for a in used]),
            _median_float([a.size_wlh[1] for a in used]),
            _median_float([a.size_wlh[2] for a in used]),
        )
    else:
        cons_wlh = last_wlh

    # Circular-mean yaw and recency-weighted XYZ consensus for stationary mode
    t_last_s = last.timestamp_us / _US_TO_S
    rec_weights = [math.exp(((a.timestamp_us / _US_TO_S) - t_last_s) / 1.5) for a in used]
    sw = sum(rec_weights)
    raw_cx = sum(w * float(a.center_xyz[0]) for w, a in zip(rec_weights, used)) / sw
    raw_cy = sum(w * float(a.center_xyz[1]) for w, a in zip(rec_weights, used)) / sw
    raw_cz = sum(w * float(a.center_xyz[2]) for w, a in zip(rec_weights, used)) / sw
    sin_sum = sum(w * math.sin(float(yaw_from_quat(a.rotation_wxyz))) for w, a in zip(rec_weights, used)) / sw
    cos_sum = sum(w * math.cos(float(yaw_from_quat(a.rotation_wxyz))) for w, a in zip(rec_weights, used)) / sw
    cons_yaw = math.atan2(sin_sum, cos_sum) if math.hypot(sin_sum, cos_sum) > 1e-6 else last_yaw

    if len(used) == 1:
        # Check if auxiliary causal observations (<= cutoff) provide a velocity cue before the single anchor!
        vx_aux, vy_aux, has_aux_v = 0.0, 0.0, False
        prior_obs = [o for o in aux_obs if 0.05 <= (last.timestamp_us - o.timestamp_us) / _US_TO_S <= 2.5]
        if prior_obs:
            o_prev = prior_obs[-1]
            dt_o = (last.timestamp_us - o_prev.timestamp_us) / _US_TO_S
            dx_o = last_xyz[0] - o_prev.center_xyz[0]
            dy_o = last_xyz[1] - o_prev.center_xyz[1]
            sp_o = math.hypot(dx_o, dy_o) / dt_o
            if sp_o <= prior.max_speed_mps and o_prev.confidence >= 0.50:
                vx_aux = dx_o / dt_o
                vy_aux = dy_o / dt_o
                has_aux_v = True
        elif aux_obs and aux_obs[-1].velocity_xy is not None and aux_obs[-1].timestamp_us == last.timestamp_us:
            vx0, vy0 = aux_obs[-1].velocity_xy
            if math.hypot(vx0, vy0) <= prior.max_speed_mps and aux_obs[-1].confidence >= 0.50:
                vx_aux, vy_aux, has_aux_v = vx0, vy0, True

        v_aux = math.hypot(vx_aux, vy_aux)
        c_yaw = math.atan2(vy_aux, vx_aux) if v_aux > 1e-6 else last_yaw
        return _CausalKinematicsSummary(
            used_anchors=used,
            anchor_sample_tokens=(last.sample_token,),
            anchor_frame_indices=(last.frame_index,),
            latest_dt_s=None,
            history_span_s=0.0,
            cadence_regularity=0.0,
            jitter_residual_m=0.0,
            is_oscillating_jitter=False,
            is_within_stationary_envelope=not has_aux_v or v_aux < 0.15,
            consensus_xyz=last_xyz,
            consensus_wlh=last_wlh,
            consensus_yaw=last_yaw,
            last_xyz=last_xyz,
            last_wlh=last_wlh,
            last_rot=last_rot,
            last_yaw=last_yaw,
            vx_mps=vx_aux,
            vy_mps=vy_aux,
            v_xy_mps=v_aux,
            vz_damped_mps=0.0,
            chord_yaw=c_yaw,
            dyaw_latest_rad=0.0,
            omega_rps=0.0,
            is_convex_c_turn=False,
            accel_lon_mps2=0.0,
            accel_r2=0.0,
            rear_axle_lr_m=lr,
            wheelbase_m=l_wb,
            rear_v_mps=v_aux,
            rear_chord_yaw=c_yaw,
            rear_is_convex_c_turn=False,
            ackermann_kappa_inv_m=0.0,
            has_aux_velocity=has_aux_v,
        )

    prev = used[-2]
    dt_curr = (last.timestamp_us - prev.timestamp_us) / _US_TO_S
    span_s = (last.timestamp_us - used[0].timestamp_us) / _US_TO_S

    dts = [(used[i].timestamp_us - used[i - 1].timestamp_us) / _US_TO_S for i in range(1, len(used))]
    mean_dt = sum(dts) / len(dts)
    std_dt = math.sqrt(sum((d - mean_dt) ** 2 for d in dts) / len(dts)) if len(dts) > 1 else 0.0
    cadence_reg = max(0.0, min(1.0, 1.0 - std_dt / max(mean_dt, 0.1)))

    dx = last_xyz[0] - float(prev.center_xyz[0])
    dy = last_xyz[1] - float(prev.center_xyz[1])
    dz = last_xyz[2] - float(prev.center_xyz[2])
    d_xy = math.hypot(dx, dy)
    vx = dx / dt_curr
    vy = dy / dt_curr
    v_xy = d_xy / dt_curr

    # Road-grade-bounded Z velocity (cures flat-Z error on ramps while rejecting height-edit blunders)
    vz_raw = dz / dt_curr
    max_vz = max(cfg.min_road_grade_abs_mps, cfg.max_road_grade_ratio * v_xy)
    if abs(vz_raw) <= max_vz:
        vz_damped = vz_raw
    elif abs(vz_raw) <= 2.0 * max_vz:
        # Smooth linear taper to zero between [max_vz, 2*max_vz]
        taper = 2.0 - abs(vz_raw) / max(max_vz, 1e-6)
        vz_damped = vz_raw * max(0.0, taper)
    else:
        vz_damped = 0.0

    # Check oscillating jitter vs monotonic drift/motion
    max_dist_from_last = max(
        math.hypot(last_xyz[0] - float(a.center_xyz[0]), last_xyz[1] - float(a.center_xyz[1]))
        for a in used
    )
    stat_env = max(cfg.stationary_env_base_m, 0.06 * min(W, L))
    within_stat_env = max_dist_from_last <= stat_env and v_xy < 0.25

    is_osc_jitter = False
    jitter_res_m = 0.0
    if len(used) >= 3:
        a_prev2 = used[-3]
        dx0 = float(prev.center_xyz[0]) - float(a_prev2.center_xyz[0])
        dy0 = float(prev.center_xyz[1]) - float(a_prev2.center_xyz[1])
        d0 = math.hypot(dx0, dy0)
        if d_xy <= cfg.stationary_osc_step_m and d0 <= cfg.stationary_osc_step_m:
            if (dx * dx0 + dy * dy0) < -1e-6:
                is_osc_jitter = True
        # Linear constant-velocity residual across last 3 anchors
        dt0 = (prev.timestamp_us - a_prev2.timestamp_us) / _US_TO_S
        pred_prev_x = float(a_prev2.center_xyz[0]) + (last_xyz[0] - float(a_prev2.center_xyz[0])) * (
            dt0 / (dt0 + dt_curr)
        )
        pred_prev_y = float(a_prev2.center_xyz[1]) + (last_xyz[1] - float(a_prev2.center_xyz[1])) * (
            dt0 / (dt0 + dt_curr)
        )
        jitter_res_m = math.hypot(float(prev.center_xyz[0]) - pred_prev_x, float(prev.center_xyz[1]) - pred_prev_y)

    # Stationary consensus XYZ: only blend toward past mean when steps actually oscillate!
    # When steps are monotonic (even tiny 1-2 cm/frame drift), keeping last_xyz avoids backward lag!
    if is_osc_jitter and within_stat_env:
        cons_xyz: Vec3 = (
            0.55 * last_xyz[0] + 0.45 * raw_cx,
            0.55 * last_xyz[1] + 0.45 * raw_cy,
            0.60 * last_xyz[2] + 0.40 * raw_cz,
        )
    else:
        cons_xyz = last_xyz
        cons_yaw = last_yaw

    prev_yaw_opt = _extract_planar_yaw(quat_normalize(prev.rotation_wxyz))
    prev_yaw = prev_yaw_opt if prev_yaw_opt is not None else float(yaw_from_quat(prev.rotation_wxyz))
    dyaw = wrap_angle_rad(last_yaw - prev_yaw)
    omega = dyaw / dt_curr

    chord_yaw = math.atan2(dy, dx) if d_xy > 1e-6 else last_yaw
    lead_yaw = wrap_angle_rad(last_yaw - chord_yaw)
    lag_yaw = wrap_angle_rad(chord_yaw - prev_yaw)
    max_omega_rps = math.radians(prior.max_yaw_rate_deg_s)
    is_convex_c_turn = (
        d_xy >= cfg.min_turn_disp_m
        and abs(math.degrees(dyaw)) < 160.0
        and abs(omega) <= max_omega_rps
        and (lead_yaw * dyaw > 0.0)
        and (lag_yaw * dyaw > 0.0)
        and min(math.cos(lead_yaw), math.cos(lag_yaw)) >= 0.35
    )

    # Rear-axle reference reduction for non-holonomic Ackermann bicycle
    if lr > 0.0 and l_wb > 0.0:
        rx_prev = float(prev.center_xyz[0]) - lr * math.cos(prev_yaw)
        ry_prev = float(prev.center_xyz[1]) - lr * math.sin(prev_yaw)
        rx_last = last_xyz[0] - lr * math.cos(last_yaw)
        ry_last = last_xyz[1] - lr * math.sin(last_yaw)
        drx = rx_last - rx_prev
        dry = ry_last - ry_prev
        dr_xy = math.hypot(drx, dry)
        rear_v = dr_xy / dt_curr
        rear_chord = math.atan2(dry, drx) if dr_xy > 1e-6 else last_yaw
        r_lead = wrap_angle_rad(last_yaw - rear_chord)
        r_lag = wrap_angle_rad(rear_chord - prev_yaw)
        rear_c_turn = (
            dr_xy >= 0.08
            and abs(math.degrees(dyaw)) < 160.0
            and abs(omega) <= max_omega_rps
            and (r_lead * dyaw > 0.0)
            and (r_lag * dyaw > 0.0)
            and min(math.cos(r_lead), math.cos(r_lag)) >= 0.35
        )
        ds_rear = dr_xy / max(0.5, sinc_rad(0.5 * dyaw))
        kappa_max = math.tan(math.radians(prior.max_steer_deg)) / l_wb
        kappa_raw = dyaw / max(ds_rear, 0.15) if rear_c_turn else 0.0
        kappa = max(-kappa_max, min(kappa_max, kappa_raw))
    else:
        rear_v = v_xy
        rear_chord = chord_yaw
        rear_c_turn = False
        kappa = 0.0

    # Cadence-gated longitudinal acceleration (>= 1.45s span, directional consistency, R^2 gate)
    accel_lon = 0.0
    accel_r2 = 0.0
    if len(used) >= 3 and span_s >= cfg.min_accel_span_s and v_xy >= 0.45:
        seg_samples: list[tuple[float, float, float]] = []
        dir_consistent = True
        for i in range(1, len(used)):
            a0 = used[i - 1]
            a1 = used[i]
            dti = (a1.timestamp_us - a0.timestamp_us) / _US_TO_S
            dxi = float(a1.center_xyz[0]) - float(a0.center_xyz[0])
            dyi = float(a1.center_xyz[1]) - float(a0.center_xyz[1])
            di = math.hypot(dxi, dyi)
            if di > 0.20 and d_xy > 0.20:
                cos_align = (dxi * dx + dyi * dy) / (di * d_xy)
                if cos_align < 0.72:
                    dir_consistent = False
                    break
            t_mid = 0.5 * ((a0.timestamp_us + a1.timestamp_us) / _US_TO_S) - t_last_s
            w_i = math.exp(t_mid / 2.2)
            seg_samples.append((t_mid, di / dti, w_i))
        if dir_consistent and len(seg_samples) >= 2:
            w_tot = sum(w for _, _, w in seg_samples)
            t_bar = sum(w * tm for tm, _, w in seg_samples) / w_tot
            v_bar = sum(w * vs for _, vs, w in seg_samples) / w_tot
            num = sum(w * (tm - t_bar) * (vs - v_bar) for tm, vs, w in seg_samples)
            den = sum(w * (tm - t_bar) ** 2 for tm, _, w in seg_samples)
            if den > 1e-8:
                a_raw = num / den
                ss_tot = sum(w * (vs - v_bar) ** 2 for _, vs, w in seg_samples)
                ss_res = sum(w * (vs - (v_bar + a_raw * (tm - t_bar))) ** 2 for tm, vs, w in seg_samples)
                r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-8 else 0.0
                accel_r2 = max(0.0, min(1.0, r2))
                # Smooth cadence factor between [1.1s, 1.6s]
                cad_gate = max(0.0, min(1.0, (span_s - 1.10) / 0.50))
                if abs(a_raw) >= cfg.accel_deadzone_mps2 and (len(seg_samples) == 2 or accel_r2 >= cfg.min_accel_r2):
                    a_scaled = cad_gate * cfg.accel_gain * a_raw
                    accel_lon = max(-prior.max_decel_mps2, min(prior.max_accel_mps2, a_scaled))

    return _CausalKinematicsSummary(
        used_anchors=used,
        anchor_sample_tokens=tuple(a.sample_token for a in used),
        anchor_frame_indices=tuple(a.frame_index for a in used),
        latest_dt_s=dt_curr,
        history_span_s=span_s,
        cadence_regularity=cadence_reg,
        jitter_residual_m=jitter_res_m,
        is_oscillating_jitter=is_osc_jitter,
        is_within_stationary_envelope=within_stat_env,
        consensus_xyz=cons_xyz,
        consensus_wlh=cons_wlh,
        consensus_yaw=cons_yaw,
        last_xyz=last_xyz,
        last_wlh=last_wlh,
        last_rot=last_rot,
        last_yaw=last_yaw,
        vx_mps=vx,
        vy_mps=vy,
        v_xy_mps=v_xy,
        vz_damped_mps=vz_damped,
        chord_yaw=chord_yaw,
        dyaw_latest_rad=dyaw,
        omega_rps=omega,
        is_convex_c_turn=is_convex_c_turn,
        accel_lon_mps2=accel_lon,
        accel_r2=accel_r2,
        rear_axle_lr_m=lr,
        wheelbase_m=l_wb,
        rear_v_mps=rear_v,
        rear_chord_yaw=rear_chord,
        rear_is_convex_c_turn=rear_c_turn,
        ackermann_kappa_inv_m=kappa,
        has_aux_velocity=False,
    )


# ---------------------------------------------------------------------------
# Priority 1: Causal Empirical Anchor-Noise Estimation & Noise-Aware Denoising
# ---------------------------------------------------------------------------

_MAD_TO_SIGMA: float = 1.0 / 0.6744897501960817
_HALF_NORMAL_TO_SIGMA: float = math.sqrt(math.pi / 2.0)

# Methods whose kinematic estimate is re-derived by the noise-aware layer. Legacy / Phase C
# reference methods (`hold`, `studio_gated_cv`, `c11_*`, `phase_c_extrap`) keep raw anchors.
_NOISE_AWARE_METHODS: frozenset[str] = frozenset(
    {"imm", "imm_adaptive", "auto", "adaptive", "stationary", "cv", "cv_3d", "ca", "ctrv", "ctra", "ackermann"}
)


def _diff2_residuals(ts: Sequence[float], vals: Sequence[float]) -> list[float]:
    """Non-uniform 2nd-order (linear interpolation) residuals normalized to unit white-noise variance."""
    out: list[float] = []
    for i in range(1, len(ts) - 1):
        span = ts[i + 1] - ts[i - 1]
        if span <= 1e-6:
            continue
        u = (ts[i] - ts[i - 1]) / span
        pred = (1.0 - u) * vals[i - 1] + u * vals[i + 1]
        out.append((vals[i] - pred) / math.sqrt(1.0 + (1.0 - u) ** 2 + u * u))
    return out


def _diff3_residuals(ts: Sequence[float], vals: Sequence[float]) -> list[float]:
    """Non-uniform 3rd-order (quadratic Lagrange) residuals normalized to unit white-noise variance.

    Exactly zero on constant-acceleration / constant-turn-rate segments, so genuine smooth maneuvers
    do not masquerade as measurement noise.
    """
    out: list[float] = []
    for i in range(len(ts) - 3):
        ta, tb, tc, td = ts[i], ts[i + 1], ts[i + 2], ts[i + 3]
        da = (ta - tc) * (ta - td)
        dc = (tc - ta) * (tc - td)
        dd = (td - ta) * (td - tc)
        if abs(da) < 1e-9 or abs(dc) < 1e-9 or abs(dd) < 1e-9:
            continue
        wa = (tb - tc) * (tb - td) / da
        wc = (tb - ta) * (tb - td) / dc
        wd = (tb - ta) * (tb - tc) / dd
        pred = wa * vals[i] + wc * vals[i + 2] + wd * vals[i + 3]
        out.append((vals[i + 1] - pred) / math.sqrt(1.0 + wa * wa + wc * wc + wd * wd))
    return out


def _robust_scale(abs_res: Sequence[float]) -> float:
    if not abs_res:
        return 0.0
    if len(abs_res) == 1:
        return float(abs_res[0]) * _HALF_NORMAL_TO_SIGMA
    return _median_float(abs_res) * _MAD_TO_SIGMA


def _robust_sigma_1d(ts: Sequence[float], vals: Sequence[float], cap: float) -> float:
    r2 = _diff2_residuals(ts, vals)
    if not r2:
        return 0.0
    s = _robust_scale([abs(v) for v in r2])
    if len(ts) >= 4:
        r3 = _diff3_residuals(ts, vals)
        if r3:
            s = min(s, _robust_scale([abs(v) for v in r3]))
    return min(cap, max(0.0, s))


def _ols_line(ts: Sequence[float], vals: Sequence[float]) -> tuple[float, float, float, float, float]:
    """OLS line evaluated at t = 0 (latest anchor). Returns (v0, slope, S_tt, t_mean, rms_residual)."""
    n = len(ts)
    tm = sum(ts) / n
    vm = sum(vals) / n
    stt = sum((t - tm) ** 2 for t in ts)
    if stt <= 1e-12:
        return vm, 0.0, 0.0, tm, 0.0
    slope = sum((t - tm) * (v - vm) for t, v in zip(ts, vals)) / stt
    v0 = vm - slope * tm
    if n <= 2:
        return v0, slope, stt, tm, 0.0
    ss = sum((v - (v0 + slope * t)) ** 2 for t, v in zip(ts, vals))
    return v0, slope, stt, tm, math.sqrt(ss / max(1, n - 2))


def _adaptive_line_1d(
    ts: Sequence[float],
    vals: Sequence[float],
    sigma: float,
    *,
    floor: float,
    rms_mult: float = 1.85,
    end_mult: float = 2.50,
) -> tuple[float, float, float, float, int]:
    """Largest maneuver-consistent suffix line fit (innovation/maneuver-break detection).

    Grows the window from the 2 most recent anchors while the residual RMS and the newest/oldest
    point residuals stay inside the empirical noise envelope, so genuine turns/braking are not
    over-smoothed. Returns (v0, slope, S_tt, t_mean, k_used).
    """
    n = len(ts)
    v0, sl, stt, tm, _ = _ols_line(ts[-2:], vals[-2:])
    best = (v0, sl, stt, tm, 2 if n >= 2 else n)
    sig = max(sigma, floor)
    for k in range(3, n + 1):
        st = ts[-k:]
        sv = vals[-k:]
        c0, cs, cstt, ctm, rms = _ols_line(st, sv)
        if (
            rms <= rms_mult * sig
            and abs(sv[-1] - c0) <= end_mult * sig
            and abs(sv[0] - (c0 + cs * st[0])) <= end_mult * sig
        ):
            best = (c0, cs, cstt, ctm, k)
        else:
            break
    return best


def _adaptive_line_2d(
    ts: Sequence[float],
    xs: Sequence[float],
    ys: Sequence[float],
    sigma: float,
    *,
    floor: float = 0.0015,
    rms_mult: float = 1.85,
    end_mult: float = 2.60,
) -> tuple[float, float, float, float, float, float, int]:
    """2D constant-velocity WLS over the largest consistent suffix. Returns (x0, y0, vx, vy, S_tt, t_mean, k)."""
    n = len(ts)
    x0, vx, stt, tm, _ = _ols_line(ts[-2:], xs[-2:])
    y0, vy, _, _, _ = _ols_line(ts[-2:], ys[-2:])
    best = (x0, y0, vx, vy, stt, tm, 2 if n >= 2 else n)
    sig = max(sigma, floor)
    lim_end = end_mult * math.sqrt(2.0) * sig
    for k in range(3, n + 1):
        st = ts[-k:]
        sx = xs[-k:]
        sy = ys[-k:]
        cx0, cvx, cstt, ctm, rx = _ols_line(st, sx)
        cy0, cvy, _, _, ry = _ols_line(st, sy)
        rms2 = math.sqrt(0.5 * (rx * rx + ry * ry))
        e_new = math.hypot(sx[-1] - cx0, sy[-1] - cy0)
        e_old = math.hypot(sx[0] - (cx0 + cvx * st[0]), sy[0] - (cy0 + cvy * st[0]))
        if rms2 <= rms_mult * sig and e_new <= lim_end and e_old <= lim_end:
            best = (cx0, cy0, cvx, cvy, cstt, ctm, k)
        else:
            break
    return best


def _stationary_suffix_1d(
    vals: Sequence[float],
    sigma: float,
    *,
    radius_mult: float,
    max_radius: float,
    floor: float,
) -> tuple[float, int]:
    """Mean of the largest recent suffix consistent with a constant value (stationary noise ball)."""
    n = len(vals)
    rad = min(max_radius, radius_mult * max(sigma, floor))
    best_m, best_k = float(vals[-1]), 1
    for k in range(2, n + 1):
        sub = vals[-k:]
        m = sum(sub) / k
        if max(abs(v - m) for v in sub) <= rad:
            best_m, best_k = m, k
        else:
            break
    return best_m, best_k


def _stationary_suffix_2d(
    xs: Sequence[float],
    ys: Sequence[float],
    sigma: float,
    *,
    radius_mult: float,
    max_radius: float,
) -> tuple[float, float, int]:
    n = len(xs)
    rad = min(max_radius, radius_mult * math.sqrt(2.0) * max(sigma, 0.0012))
    bx, by, bk = float(xs[-1]), float(ys[-1]), 1
    for k in range(2, n + 1):
        sx = xs[-k:]
        sy = ys[-k:]
        mx = sum(sx) / k
        my = sum(sy) / k
        if max(math.hypot(x - mx, y - my) for x, y in zip(sx, sy)) <= rad:
            bx, by, bk = mx, my, k
        else:
            break
    return bx, by, bk


def estimate_causal_anchor_noise(
    anchors: Sequence[AnchorBox],
    prior: ClassKinematicPrior,
    cfg: MotionModelConfig = DEFAULT_MOTION_MODEL_CONFIG,
) -> tuple[float, float, float, bool]:
    """Strictly causal empirical per-anchor noise estimate from the observed anchor history.

    Returns `(sigma_pos_xy_m, sigma_z_m, sigma_yaw_rad, is_verified_clean)`.

    - `N >= 3`: robust (MAD) normalized 2nd/3rd-order difference residuals per channel (3rd-order is
      exactly zero on constant-acceleration / constant-turn segments), lateral cross-track residual
      (non-holonomic crab jitter, immune to longitudinal braking), and cross-channel consistency
      (clean tracks have zero angular residual even across piecewise-linear keyframe kinks, while human
      box fits always carry ~0.1-0.5 deg angular jitter).
    - `N == 2`: physical cues only - non-holonomic impossible yaw change for the observed displacement,
      lateral crab displacement at walking-pace displacement, sub-degree yaw jitter, stationary-class
      jitter -> conservative class-agnostic human-confirmation noise floor.
    Never reads any oracle/human provenance flag.
    """
    n = len(anchors)
    if n < 2:
        return 0.0, 0.0, 0.0, True
    t_last = anchors[-1].timestamp_us / _US_TO_S
    ts = [(a.timestamp_us / _US_TO_S) - t_last for a in anchors]
    xs = [float(a.center_xyz[0]) for a in anchors]
    ys = [float(a.center_xyz[1]) for a in anchors]
    zs = [float(a.center_xyz[2]) for a in anchors]
    y_last = float(yaw_from_quat(anchors[-1].rotation_wxyz))
    yaws = [y_last + wrap_angle_rad(float(yaw_from_quat(a.rotation_wxyz)) - y_last) for a in anchors]
    yaw_thr = math.radians(cfg.noise_detect_yaw_deg)

    if n >= 3:
        sx = _robust_sigma_1d(ts, xs, cap=0.08)
        sy = _robust_sigma_1d(ts, ys, cap=0.08)
        s_xy = math.sqrt(0.5 * (sx * sx + sy * sy))
        r2x = _diff2_residuals(ts, xs)
        r2y = _diff2_residuals(ts, ys)
        if r2x and r2y and len(r2x) == len(r2y):
            r_lat = [
                abs(-rx * math.sin(yaws[i + 1]) + ry * math.cos(yaws[i + 1]))
                for i, (rx, ry) in enumerate(zip(r2x, r2y))
            ]
            s_lat = _robust_scale(r_lat)
            s_xy = min(s_xy, max(s_lat, 0.55 * s_xy))
        s_z = _robust_sigma_1d(ts, zs, cap=0.06)
        s_yaw = _robust_sigma_1d(ts, yaws, cap=math.radians(3.0))
        if s_yaw < math.radians(0.05) and s_z < 0.0025:
            # Angularly & vertically clean history: XY residual is genuine maneuver, not click noise.
            s_xy = min(s_xy, 0.0025)
        elif s_yaw > yaw_thr:
            # Clear angular click jitter: guard against lucky small-sample collinearity in XY / Z.
            ratio = s_yaw / math.radians(0.25)
            s_xy = max(s_xy, min(0.012, 0.008 * ratio))
            s_z = max(s_z, min(0.010, 0.006 * ratio))
        clean = s_xy < cfg.noise_detect_xy_m and s_z < cfg.noise_detect_z_m and s_yaw < yaw_thr
        return s_xy, s_z, s_yaw, clean

    # N == 2: physical non-holonomic / stationary-class cues
    dx = xs[-1] - xs[-2]
    dy = ys[-1] - ys[-2]
    d_xy = math.hypot(dx, dy)
    dyaw = abs(yaws[-1] - yaws[-2])
    d_lat = abs(-dx * math.sin(y_last) + dy * math.cos(y_last))
    L = float(anchors[-1].size_wlh[1])
    l_wb = max(0.35, prior.wheelbase_ratio * L) if prior.wheelbase_ratio > 0.0 else 0.0
    kappa_max = (math.tan(math.radians(prior.max_steer_deg)) / l_wb) if l_wb > 0.0 else 1.5
    cue = 0.0
    if prior.family == "stationary":
        if d_xy < 0.12 and dyaw > math.radians(0.025):
            cue = 1.0
    elif prior.rear_axle_ratio > 0.0:
        excess_yaw = dyaw - kappa_max * d_xy
        if excess_yaw > math.radians(0.025) and d_xy < 0.20:
            cue = 1.0
        elif d_xy < 0.10 and d_lat > 0.0025 and d_lat > 0.30 * d_xy:
            cue = 0.9
        elif math.radians(0.03) < dyaw < math.radians(1.0) and d_xy >= 0.10 and d_lat < 0.05:
            cue = 0.7
    else:
        if d_xy < 0.08 and dyaw > math.radians(0.04):
            cue = 1.0
        elif dyaw > math.radians(0.04) and d_lat > 0.002:
            cue = 0.75
    if cue <= 0.0:
        return 0.0, 0.0, 0.0, True
    return (
        cfg.noise_n2_xy_floor_m * cue,
        cfg.noise_n2_z_floor_m * cue,
        math.radians(cfg.noise_n2_yaw_floor_deg) * cue,
        False,
    )


def _apply_noise_aware_denoising(
    kin: _CausalKinematicsSummary,
    prior: ClassKinematicPrior,
    cfg: MotionModelConfig,
) -> _CausalKinematicsSummary:
    """Re-derive cutoff pose, velocity, vertical rate and yaw rate under empirically detected anchor noise.

    Verified-clean histories are returned unchanged (bit-exact Wave 3 kinematics).
    """
    used = kin.used_anchors
    if not cfg.noise_aware_denoise or len(used) < 2 or kin.latest_dt_s is None:
        return kin
    s_xy, s_z, s_yaw, clean = estimate_causal_anchor_noise(used, prior, cfg)
    if clean:
        if s_xy == 0.0 and s_z == 0.0 and s_yaw == 0.0:
            return kin
        return replace(kin, noise_sigma_xy_m=s_xy, noise_sigma_z_m=s_z, noise_sigma_yaw_rad=s_yaw)
    if (
        cfg.noise_require_yaw_evidence
        and len(used) >= 3
        and s_yaw < math.radians(cfg.noise_detect_yaw_deg)
        and not kin.is_oscillating_jitter
    ):
        # Angularly clean history: XY/Z residual is maneuvering, keep Wave 3 kinematics.
        return replace(kin, noise_sigma_xy_m=s_xy, noise_sigma_z_m=s_z, noise_sigma_yaw_rad=s_yaw)

    dt = kin.latest_dt_s
    t_last = used[-1].timestamp_us / _US_TO_S
    ts = [(a.timestamp_us / _US_TO_S) - t_last for a in used]
    xs = [float(a.center_xyz[0]) for a in used]
    ys = [float(a.center_xyz[1]) for a in used]
    zs = [float(a.center_xyz[2]) for a in used]
    y_ref = kin.last_yaw
    yaws = [y_ref + wrap_angle_rad(float(yaw_from_quat(a.rotation_wxyz)) - y_ref) for a in used]
    yaws[-1] = y_ref

    # --- XY: maneuver-aware multi-anchor WLS velocity + SNR stationary test + Wiener/lateral shrinkage
    x0l, y0l, vxl, vyl, stt_xy, tm_xy, k_xy = _adaptive_line_2d(ts, xs, ys, s_xy)
    v_lin = math.hypot(vxl, vyl)
    sig_v = s_xy / math.sqrt(max(stt_xy, 1e-12))
    snr_v = v_lin / sig_v if sig_v > 1e-9 else 1e9
    gate_v = cfg.noise_snr_v_gate
    if snr_v < gate_v:
        x0, y0, k_st = _stationary_suffix_2d(
            xs, ys, s_xy,
            radius_mult=cfg.noise_stationary_radius_mult,
            max_radius=cfg.noise_stationary_max_radius_m,
        )
        vx = vy = 0.0
        xy_stat = True
        pose_sig_xy = s_xy / math.sqrt(k_st)
    else:
        xy_stat = False
        g_v = max(0.0, 1.0 - (cfg.noise_wiener_scale * gate_v / max(snr_v, 1e-6)) ** 2)
        if prior.rear_axle_ratio > 0.0:
            cy, sy_ = math.cos(y_ref), math.sin(y_ref)
            v_lon = vxl * cy + vyl * sy_
            v_lat = -vxl * sy_ + vyl * cy
            snr_lat = abs(v_lat) / sig_v if sig_v > 1e-9 else 1e9
            g_lat = max(0.0, 1.0 - (cfg.noise_lateral_snr_gate / max(snr_lat, 1e-6)) ** 2)
            v_lon *= g_v
            v_lat *= g_v * g_lat
            vx = v_lon * cy - v_lat * sy_
            vy = v_lon * sy_ + v_lat * cy
        else:
            vx = vxl * g_v
            vy = vyl * g_v
        x0, y0 = x0l, y0l
        pose_sig_xy = s_xy * math.sqrt(1.0 / k_xy + (tm_xy * tm_xy) / max(stt_xy, 1e-12))
    v_xy = math.hypot(vx, vy)

    # --- Z: per-channel WLS + vertical SNR gate (>= gate * sigma_vz) + road-grade bound
    z0l, vzl, stt_z, _, _ = _adaptive_line_1d(ts, zs, s_z, floor=0.0015)
    sig_vz = s_z / math.sqrt(max(stt_z, 1e-12))
    snr_z = abs(vzl) / sig_vz if sig_vz > 1e-9 else 1e9
    max_vz = max(cfg.min_road_grade_abs_mps, cfg.max_road_grade_ratio * max(v_xy, v_lin))
    if abs(vzl) <= max_vz:
        vz_cap = vzl
    elif abs(vzl) <= 2.0 * max_vz:
        vz_cap = vzl * max(0.0, 2.0 - abs(vzl) / max(max_vz, 1e-6))
    else:
        vz_cap = 0.0
    if snr_z < cfg.noise_snr_z_gate:
        z0, _ = _stationary_suffix_1d(
            zs, s_z, radius_mult=cfg.noise_stationary_radius_mult, max_radius=0.09, floor=0.0012
        )
        vz = 0.0
    else:
        g_z = max(0.0, 1.0 - (cfg.noise_wiener_scale * cfg.noise_snr_z_gate / max(snr_z, 1e-6)) ** 2)
        z0 = z0l
        vz = vz_cap * g_z

    # --- Yaw: WLS yaw/yaw-rate + angular SNR gate + non-holonomic curvature bound
    yaw0l, oml, stt_y, tm_y, k_y = _adaptive_line_1d(ts, yaws, s_yaw, floor=0.0005)
    sig_om = s_yaw / math.sqrt(max(stt_y, 1e-12))
    snr_om = abs(oml) / sig_om if sig_om > 1e-9 else 1e9
    l_wb = kin.wheelbase_m
    if l_wb > 0.0:
        om_cap = v_xy * math.tan(math.radians(prior.max_steer_deg)) / l_wb
    else:
        om_cap = math.radians(prior.max_yaw_rate_deg_s)
    gate_om = cfg.noise_snr_yaw_gate
    if snr_om < gate_om or (xy_stat and prior.family != "vru") or abs(oml) < 1e-6:
        yaw0, k_sy = _stationary_suffix_1d(
            yaws, s_yaw, radius_mult=cfg.noise_stationary_radius_mult,
            max_radius=math.radians(4.0), floor=0.0005,
        )
        omega = 0.0
        pose_sig_yaw = s_yaw / math.sqrt(k_sy)
    else:
        g_om = max(0.0, 1.0 - (cfg.noise_wiener_scale * gate_om / max(snr_om, 1e-6)) ** 2)
        omega = max(-om_cap, min(om_cap, oml * g_om))
        yaw0 = yaw0l
        pose_sig_yaw = s_yaw * math.sqrt(1.0 / k_y + (tm_y * tm_y) / max(stt_y, 1e-12))

    # --- Re-derive turn / C-turn convexity / rear-axle Ackermann features from denoised state
    dyaw = omega * dt
    d_xy = v_xy * dt
    chord_yaw = math.atan2(vy, vx) if v_xy > 1e-6 else yaw0
    prev_yaw = yaw0 - dyaw
    lead_yaw = wrap_angle_rad(yaw0 - chord_yaw)
    lag_yaw = wrap_angle_rad(chord_yaw - prev_yaw)
    max_omega_rps = math.radians(prior.max_yaw_rate_deg_s)
    is_c_turn = (
        not xy_stat
        and d_xy >= cfg.min_turn_disp_m
        and abs(math.degrees(dyaw)) < 160.0
        and abs(omega) <= max_omega_rps
        and (lead_yaw * dyaw > 0.0)
        and (lag_yaw * dyaw > 0.0)
        and min(math.cos(lead_yaw), math.cos(lag_yaw)) >= 0.35
    )
    lr = kin.rear_axle_lr_m
    if lr > 0.0 and l_wb > 0.0 and not xy_stat:
        px_prev, py_prev = x0 - vx * dt, y0 - vy * dt
        drx = (x0 - lr * math.cos(yaw0)) - (px_prev - lr * math.cos(prev_yaw))
        dry = (y0 - lr * math.sin(yaw0)) - (py_prev - lr * math.sin(prev_yaw))
        dr_xy = math.hypot(drx, dry)
        rear_v = dr_xy / dt
        rear_chord = math.atan2(dry, drx) if dr_xy > 1e-6 else yaw0
        r_lead = wrap_angle_rad(yaw0 - rear_chord)
        r_lag = wrap_angle_rad(rear_chord - prev_yaw)
        rear_c = (
            dr_xy >= 0.08
            and abs(math.degrees(dyaw)) < 160.0
            and abs(omega) <= max_omega_rps
            and (r_lead * dyaw > 0.0)
            and (r_lag * dyaw > 0.0)
            and min(math.cos(r_lead), math.cos(r_lag)) >= 0.35
        )
        ds_rear = dr_xy / max(0.5, sinc_rad(0.5 * dyaw))
        kappa_max = math.tan(math.radians(prior.max_steer_deg)) / l_wb
        kappa = max(-kappa_max, min(kappa_max, dyaw / max(ds_rear, 0.15) if rear_c else 0.0))
    else:
        rear_v = v_xy
        rear_chord = chord_yaw
        rear_c = False
        kappa = 0.0

    new_rot = _apply_yaw_delta(kin.last_rot, wrap_angle_rad(yaw0 - y_ref))
    new_yaw = wrap_angle_rad(yaw0)
    pose = (x0, y0, z0)
    return replace(
        kin,
        last_xyz=pose,
        last_rot=new_rot,
        last_yaw=new_yaw,
        consensus_xyz=pose,
        consensus_yaw=new_yaw,
        is_oscillating_jitter=xy_stat,
        is_within_stationary_envelope=xy_stat or kin.is_within_stationary_envelope,
        vx_mps=vx,
        vy_mps=vy,
        v_xy_mps=v_xy,
        vz_damped_mps=vz,
        chord_yaw=chord_yaw,
        dyaw_latest_rad=dyaw,
        omega_rps=omega,
        is_convex_c_turn=is_c_turn,
        accel_lon_mps2=0.0 if xy_stat else kin.accel_lon_mps2,
        rear_v_mps=rear_v,
        rear_chord_yaw=rear_chord,
        rear_is_convex_c_turn=rear_c,
        ackermann_kappa_inv_m=kappa,
        noise_sigma_xy_m=s_xy,
        noise_sigma_z_m=s_z,
        noise_sigma_yaw_rad=s_yaw,
        is_verified_clean=False,
        noise_denoised=True,
        noise_sigma_v_mps=sig_v,
        noise_sigma_omega_rps=sig_om,
        noise_pose_sigma_xy_m=pose_sig_xy,
        noise_pose_sigma_yaw_rad=pose_sig_yaw,
        stationary_vz_mps=vz if xy_stat else 0.0,
    )


def _extract_causal_kinematics(
    anchors: Sequence[AnchorBox],
    aux_obs: Sequence[CausalObservation],
    prior: ClassKinematicPrior,
    cfg: MotionModelConfig,
    *,
    denoise: bool = False,
) -> _CausalKinematicsSummary:
    kin = _extract_causal_kinematics_raw(anchors, aux_obs, prior, cfg)
    if denoise:
        return _apply_noise_aware_denoising(kin, prior, cfg)
    return kin


# ---------------------------------------------------------------------------
# Individual Mode Rollouts (Exact Analytical Kinematics + 6x6 Covariance)
# ---------------------------------------------------------------------------


def _damped_accel_displacement(
    v0: float,
    a0: float,
    h: float,
    tau_a: float,
) -> tuple[float, float, float]:
    """Integrate v(t) = max(0, v0 + a0 * tau_a * (1 - exp(-t / tau_a))) over t in [0, h].

    Returns (arc_distance_s, v_end, active_duration_h).
    Never reverses direction when braking to rest!
    """
    if h <= 0.0 or v0 <= 1e-9:
        if a0 > 1e-9 and h > 0.0:
            # Starting from rest
            e_term = 1.0 - math.exp(-h / tau_a)
            dist = a0 * tau_a * (h - tau_a * e_term)
            v_end = a0 * tau_a * e_term
            return max(0.0, dist), max(0.0, v_end), h
        return 0.0, 0.0, 0.0

    if abs(a0) <= 1e-9:
        return v0 * h, v0, h

    # Check if braking reaches v(t_stop) == 0 within [0, h]
    # v0 + a0 * tau_a * (1 - exp(-t / tau_a)) = 0 => 1 - exp(-t/tau_a) = -v0 / (a0 * tau_a)
    h_act = h
    if a0 < 0.0:
        ratio = -v0 / (a0 * tau_a)  # positive
        if ratio < 1.0:
            t_stop = -tau_a * math.log(max(1e-12, 1.0 - ratio))
            if t_stop < h:
                h_act = t_stop

    e_act = 1.0 - math.exp(-h_act / tau_a)
    dist = v0 * h_act + a0 * tau_a * (h_act - tau_a * e_act)
    v_end = max(0.0, v0 + a0 * tau_a * e_act)
    return max(0.0, dist), v_end, h_act


def _effective_yaw_horizon(h: float, onset_s: float, tau_w: float) -> float:
    """Keep linear yaw rate up to onset_s, then decay exponentially so long horizons do not spiral."""
    if h <= onset_s:
        return h
    return onset_s + tau_w * (1.0 - math.exp(-(h - onset_s) / tau_w))


@dataclass(frozen=True)
class _ModeRolloutPoint:
    center_xyz: Vec3
    size_wlh: Vec3
    rotation_wxyz: QuatWXYZ
    yaw_rad: float
    v_mps: float
    omega_rps: float
    accel_mps2: float
    vz_mps: float
    cov_6x6: list[list[float]]


def _build_mode_base_cov_6x6(
    kin: _CausalKinematicsSummary,
    prior: ClassKinematicPrior,
    mode: str,
) -> list[list[float]]:
    """Construct posterior 6x6 covariance P_{K|K} over (x, y, z, yaw, v, omega) at cutoff t_K.

    Scales uncertainty strictly from observed causal displacement, multi-frame jitter residual,
    and turn rate so clean stationary / steady trajectories are not penalized by artificial noise floors.
    """
    jit = min(0.10, kin.jitter_residual_m)
    v_obs = kin.v_xy_mps
    n_hist = len(kin.used_anchors)
    # Physical ~6.5mm (multi-anchor verified) to ~9.5mm (2-anchor unverified jitter) annotation noise floor:
    # Naturally yields p_iou_095 >= 0.90 on clean stationary vehicles (W/39 ~= 5cm) while keeping
    # small-footprint cones/pedestrians (W/39 ~= 1.1-1.7cm) realistically below 0.75!
    base_pos_floor = 0.0065 if (n_hist >= 4 and jit < 0.012) else (0.0080 if n_hist >= 3 else 0.0098)
    sig_xy = base_pos_floor + 0.65 * jit + 0.0025 * min(10.0, v_obs)
    sig_z = 0.75 * base_pos_floor + 0.30 * jit + 0.0045 * min(2.0, abs(kin.vz_damped_mps))
    sig_yaw = math.radians(0.28 if n_hist >= 4 else 0.42) + 0.025 * abs(kin.dyaw_latest_rad)
    if kin.latest_dt_s is None:
        # 1-anchor history: velocity and yaw-rate are unobservable unless auxiliary obs present!
        sig_v = 0.55 if kin.has_aux_velocity else (0.35 if prior.family == "stationary" else 2.50)
        sig_w = math.radians(12.0 if prior.family != "stationary" else 3.0)
    else:
        dt = max(0.1, kin.latest_dt_s)
        disp = v_obs * dt
        # Empirical velocity uncertainty scales with observed displacement + causal jitter residual
        v_floor = 0.0045 if (n_hist >= 4 and jit < 0.012) else 0.0085
        sig_v = (v_floor + 0.75 * jit + 0.14 * min(0.25, disp)) / dt + 0.050 * min(15.0, v_obs)
        sig_w = (math.radians(0.28) + 0.20 * abs(kin.dyaw_latest_rad)) / dt + 0.08 * abs(kin.omega_rps)
        if mode == "stationary" and not kin.is_within_stationary_envelope:
            sig_v = max(sig_v, v_obs + 0.5)
    return _diag_6x6(sig_xy**2, sig_xy**2, sig_z**2, sig_yaw**2, sig_v**2, sig_w**2)


def _propagate_mode_cov_to_horizon(
    P0: Sequence[Sequence[float]],
    h: float,
    yaw_mid: float,
    v_eff: float,
    omega_eff: float,
    prior: ClassKinematicPrior,
    mode: str,
) -> list[list[float]]:
    """Propagate 6x6 covariance (x, y, z, yaw, v, omega) analytically over horizon h seconds."""
    c = math.cos(yaw_mid)
    s = math.sin(yaw_mid)
    F = _diag_6x6(1.0, 1.0, 1.0, 1.0, 1.0, 1.0)
    if mode != "stationary":
        F[0][3] = -v_eff * h * s
        F[0][4] = h * c
        F[0][5] = -0.5 * v_eff * h * h * s
        F[1][3] = v_eff * h * c
        F[1][4] = h * s
        F[1][5] = 0.5 * v_eff * h * h * c
        if mode in ("ctrv", "ctra", "ackermann"):
            F[3][5] = h

    # Process noise Q(h) reflecting unmodeled longitudinal/lateral jerk, road slope, and yaw acceleration
    if mode == "stationary":
        q_lon = (0.0035 * math.sqrt(max(h, 0.01))) ** 2
        q_lat = q_lon
        q_z = (0.0025 * math.sqrt(max(h, 0.01))) ** 2
        q_yaw = (math.radians(0.18) * math.sqrt(max(h, 0.01))) ** 2
        q_v = 0.002 * h
        q_w = 0.0005 * h
    else:
        move_scale = min(1.0, v_eff / 1.50)
        sigma_a_lon = (0.018 + (1.05 if prior.family == "road_vehicle" else 0.78) * move_scale)
        sigma_a_lat = (0.014 + (0.68 if prior.family == "road_vehicle" else 0.58) * move_scale)
        if abs(omega_eff) > math.radians(4.0):
            sigma_a_lat *= 1.35
        q_lon = (0.5 * sigma_a_lon * h * h) ** 2 + ((0.003 + 0.012 * move_scale) * h) ** 2
        q_lat = (0.5 * sigma_a_lat * h * h) ** 2 + ((0.003 + 0.010 * move_scale) * h) ** 2
        q_z = ((0.0025 + 0.018 * move_scale) * h) ** 2
        sigma_alpha = math.radians(0.35 + 7.5 * move_scale)
        q_yaw = (0.5 * sigma_alpha * h * h) ** 2
        q_v = (sigma_a_lon * h) ** 2
        q_w = (sigma_alpha * h) ** 2

    # Rotate local (q_lon, q_lat) process covariance into global XY
    Q = [[0.0] * 6 for _ in range(6)]
    Q[0][0] = q_lon * c * c + q_lat * s * s
    Q[0][1] = (q_lon - q_lat) * c * s
    Q[1][0] = Q[0][1]
    Q[1][1] = q_lon * s * s + q_lat * c * c
    Q[2][2] = q_z
    Q[3][3] = q_yaw
    Q[4][4] = q_v
    Q[5][5] = q_w
    return _propagate_cov_6x6(F, P0, Q)


def _rollout_single_mode_at_horizon(
    mode: str,
    h: float,
    kin: _CausalKinematicsSummary,
    prior: ClassKinematicPrior,
    cfg: MotionModelConfig,
    P0: Sequence[Sequence[float]],
) -> _ModeRolloutPoint:
    """Evaluate exact analytical rollout for one kinematic mode at horizon h > 0."""
    dt = kin.latest_dt_s
    x0, y0, z0 = kin.last_xyz
    yaw0 = kin.last_yaw

    if mode == "stationary" or (dt is None and not kin.has_aux_velocity):
        c_xyz = kin.consensus_xyz if mode == "stationary" else kin.last_xyz
        c_wlh = kin.consensus_wlh if mode == "stationary" else kin.last_wlh
        if mode == "stationary" and kin.is_oscillating_jitter and kin.is_within_stationary_envelope:
            c_rot = _apply_yaw_delta(kin.last_rot, wrap_angle_rad(kin.consensus_yaw - yaw0))
            c_yaw = kin.consensus_yaw
        else:
            c_rot = kin.last_rot
            c_yaw = yaw0
        cov = _propagate_mode_cov_to_horizon(P0, h, c_yaw, 0.0, 0.0, prior, "stationary")
        return _ModeRolloutPoint(
            center_xyz=c_xyz,
            size_wlh=c_wlh,
            rotation_wxyz=c_rot,
            yaw_rad=c_yaw,
            v_mps=0.0,
            omega_rps=0.0,
            accel_mps2=0.0,
            vz_mps=0.0,
            cov_6x6=cov,
        )

    if mode == "cv":
        px = x0 + kin.vx_mps * h
        py = y0 + kin.vy_mps * h
        pz = z0 + kin.vz_damped_mps * h
        cov = _propagate_mode_cov_to_horizon(P0, h, kin.chord_yaw, kin.v_xy_mps, 0.0, prior, "cv")
        return _ModeRolloutPoint(
            center_xyz=(px, py, pz),
            size_wlh=kin.last_wlh,
            rotation_wxyz=kin.last_rot,
            yaw_rad=yaw0,
            v_mps=kin.v_xy_mps,
            omega_rps=0.0,
            accel_mps2=0.0,
            vz_mps=kin.vz_damped_mps,
            cov_6x6=cov,
        )

    if mode == "ca":
        a0 = kin.accel_lon_mps2
        v_at_c = max(0.0, kin.v_xy_mps + 0.35 * a0 * (dt or 0.5)) if a0 != 0.0 else kin.v_xy_mps
        s_dist, v_end, _ = _damped_accel_displacement(v_at_c, a0, h, cfg.accel_decay_tau_s)
        if kin.v_xy_mps > 1e-6:
            ux = kin.vx_mps / kin.v_xy_mps
            uy = kin.vy_mps / kin.v_xy_mps
        else:
            ux = math.cos(yaw0)
            uy = math.sin(yaw0)
        px = x0 + s_dist * ux
        py = y0 + s_dist * uy
        pz = z0 + kin.vz_damped_mps * h
        cov = _propagate_mode_cov_to_horizon(P0, h, kin.chord_yaw, v_end, 0.0, prior, "ca")
        return _ModeRolloutPoint(
            center_xyz=(px, py, pz),
            size_wlh=kin.last_wlh,
            rotation_wxyz=kin.last_rot,
            yaw_rad=yaw0,
            v_mps=v_end,
            omega_rps=0.0,
            accel_mps2=a0 * math.exp(-h / cfg.accel_decay_tau_s),
            vz_mps=kin.vz_damped_mps,
            cov_6x6=cov,
        )

    if mode == "ctrv":
        tau_w = cfg.yaw_decay_tau_s if prior.family == "road_vehicle" else 1.35
        h_w = _effective_yaw_horizon(h, cfg.yaw_decay_onset_s, tau_w)
        if kin.is_convex_c_turn and prior.family != "stationary":
            dyaw_h = kin.omega_rps * h_w
            v_arc = kin.v_xy_mps / max(0.5, sinc_rad(0.5 * kin.dyaw_latest_rad))
            dist = v_arc * h * sinc_rad(0.5 * dyaw_h)
            t_dir = kin.chord_yaw + 0.5 * kin.dyaw_latest_rad + 0.5 * dyaw_h
            px = x0 + dist * math.cos(t_dir)
            py = y0 + dist * math.sin(t_dir)
            pz = z0 + kin.vz_damped_mps * h
            pred_rot = _apply_yaw_delta(kin.last_rot, dyaw_h)
            pred_yaw = wrap_angle_rad(yaw0 + dyaw_h)
            om_eff = kin.omega_rps * math.exp(-max(0.0, h - cfg.yaw_decay_onset_s) / tau_w)
            cov = _propagate_mode_cov_to_horizon(P0, h, t_dir, v_arc, om_eff, prior, "ctrv")
            return _ModeRolloutPoint(
                center_xyz=(px, py, pz),
                size_wlh=kin.last_wlh,
                rotation_wxyz=pred_rot,
                yaw_rad=pred_yaw,
                v_mps=v_arc,
                omega_rps=om_eff,
                accel_mps2=0.0,
                vz_mps=kin.vz_damped_mps,
                cov_6x6=cov,
            )
        # Gentle non-oscillating yaw continuation when below crab/turn gate
        gentle_lim = math.radians(cfg.gentle_yaw_cont_max_deg_s)
        dyaw_lin = kin.omega_rps * _effective_yaw_horizon(h, 1.5, 1.0) if (
            abs(kin.omega_rps) <= gentle_lim and not kin.is_oscillating_jitter
        ) else 0.0
        px = x0 + kin.vx_mps * h
        py = y0 + kin.vy_mps * h
        pz = z0 + kin.vz_damped_mps * h
        pred_rot = _apply_yaw_delta(kin.last_rot, dyaw_lin)
        pred_yaw = wrap_angle_rad(yaw0 + dyaw_lin)
        cov = _propagate_mode_cov_to_horizon(P0, h, kin.chord_yaw, kin.v_xy_mps, dyaw_lin / max(h, 0.1), prior, "ctrv")
        return _ModeRolloutPoint(
            center_xyz=(px, py, pz),
            size_wlh=kin.last_wlh,
            rotation_wxyz=pred_rot,
            yaw_rad=pred_yaw,
            v_mps=kin.v_xy_mps,
            omega_rps=dyaw_lin / max(h, 1e-3),
            accel_mps2=0.0,
            vz_mps=kin.vz_damped_mps,
            cov_6x6=cov,
        )

    if mode == "ctra":
        a0 = kin.accel_lon_mps2
        v_base = kin.v_xy_mps / max(0.5, sinc_rad(0.5 * kin.dyaw_latest_rad)) if kin.is_convex_c_turn else kin.v_xy_mps
        v_at_c = max(0.0, v_base + 0.35 * a0 * (dt or 0.5)) if a0 != 0.0 else v_base
        _, v_end, h_act = _damped_accel_displacement(v_at_c, a0, h, cfg.accel_decay_tau_s)

        if kin.is_convex_c_turn and prior.family != "stationary" and h_act > 0.0:
            # Physically bound turn rate by centripetal lateral acceleration limit |v * omega| <= a_lat_max!
            v_peak = max(v_at_c, v_end, 0.5)
            omega_lat_cap = prior.max_centripetal_accel_mps2 / v_peak
            omega_b = max(-omega_lat_cap, min(omega_lat_cap, kin.omega_rps))
            tau_w = cfg.yaw_decay_tau_s if prior.family == "road_vehicle" else 1.35
            theta_start = kin.chord_yaw + 0.5 * kin.dyaw_latest_rad

            # Exact 4-point Gauss-Legendre integration of damped CTRA over [0, h_act]
            # Smoothly handles omega -> 0 with zero singularity and respects centripetal + stop-at-rest limits!
            dx_int = 0.0
            dy_int = 0.0
            for node, weight in zip(_GL4_NODES, _GL4_WEIGHTS):
                tau = node * h_act
                v_tau = max(0.0, v_at_c + a0 * cfg.accel_decay_tau_s * (1.0 - math.exp(-tau / cfg.accel_decay_tau_s)))
                psi_tau = theta_start + omega_b * _effective_yaw_horizon(tau, cfg.yaw_decay_onset_s, tau_w)
                dx_int += weight * v_tau * math.cos(psi_tau)
                dy_int += weight * v_tau * math.sin(psi_tau)
            dx_int *= h_act
            dy_int *= h_act

            dyaw_h = omega_b * _effective_yaw_horizon(h_act, cfg.yaw_decay_onset_s, tau_w)
            px = x0 + dx_int
            py = y0 + dy_int
            pz = z0 + kin.vz_damped_mps * h
            pred_rot = _apply_yaw_delta(kin.last_rot, dyaw_h)
            pred_yaw = wrap_angle_rad(yaw0 + dyaw_h)
            cov = _propagate_mode_cov_to_horizon(P0, h, theta_start + 0.5 * dyaw_h, v_end, omega_b, prior, "ctra")
            return _ModeRolloutPoint(
                center_xyz=(px, py, pz),
                size_wlh=kin.last_wlh,
                rotation_wxyz=pred_rot,
                yaw_rad=pred_yaw,
                v_mps=v_end,
                omega_rps=omega_b * math.exp(-max(0.0, h_act - cfg.yaw_decay_onset_s) / tau_w),
                accel_mps2=a0 * math.exp(-h / cfg.accel_decay_tau_s),
                vz_mps=kin.vz_damped_mps,
                cov_6x6=cov,
            )
        # Non-turn CTRA reduces smoothly to CA + gentle yaw continuation
        ca_pt = _rollout_single_mode_at_horizon("ca", h, kin, prior, cfg, P0)
        gentle_lim = math.radians(cfg.gentle_yaw_cont_max_deg_s)
        dyaw_lin = kin.omega_rps * _effective_yaw_horizon(h_act, 1.5, 1.0) if (
            abs(kin.omega_rps) <= gentle_lim and not kin.is_oscillating_jitter and h_act > 0.0
        ) else 0.0
        if abs(dyaw_lin) <= 1e-12:
            return ca_pt
        return _ModeRolloutPoint(
            center_xyz=ca_pt.center_xyz,
            size_wlh=ca_pt.size_wlh,
            rotation_wxyz=_apply_yaw_delta(kin.last_rot, dyaw_lin),
            yaw_rad=wrap_angle_rad(yaw0 + dyaw_lin),
            v_mps=ca_pt.v_mps,
            omega_rps=dyaw_lin / max(h, 1e-3),
            accel_mps2=ca_pt.accel_mps2,
            vz_mps=ca_pt.vz_mps,
            cov_6x6=ca_pt.cov_6x6,
        )

    if mode == "ackermann":
        lr = kin.rear_axle_lr_m
        l_wb = kin.wheelbase_m
        if lr <= 0.0 or l_wb <= 0.0:
            # Holonomic / stationary classes have l_r = 0 -> falls back cleanly to CTRV
            return _rollout_single_mode_at_horizon("ctrv", h, kin, prior, cfg, P0)

        a0 = kin.accel_lon_mps2
        vr_base = kin.rear_v_mps / max(0.5, sinc_rad(0.5 * kin.dyaw_latest_rad)) if kin.rear_is_convex_c_turn else kin.rear_v_mps
        vr_at_c = max(0.0, vr_base + 0.35 * a0 * (dt or 0.5)) if a0 != 0.0 else vr_base
        s_rear, vr_end, h_act = _damped_accel_displacement(vr_at_c, a0, h, cfg.accel_decay_tau_s)

        rx0 = x0 - lr * math.cos(yaw0)
        ry0 = y0 - lr * math.sin(yaw0)

        if kin.rear_is_convex_c_turn and s_rear > 0.0:
            # Bound curvature by both steering lock AND centripetal acceleration limit!
            kappa = kin.ackermann_kappa_inv_m
            v_peak = max(vr_at_c, vr_end, 0.5)
            kappa_lat_cap = prior.max_centripetal_accel_mps2 / (v_peak * v_peak)
            kappa_eff = max(-kappa_lat_cap, min(kappa_lat_cap, kappa))

            # Horizon curvature relaxation beyond onset_s so vehicle straightens out smoothly after turn
            h_ratio = _effective_yaw_horizon(h_act, cfg.yaw_decay_onset_s, cfg.yaw_decay_tau_s) / max(h_act, 1e-6)
            # Notice: dyaw_ack = kappa_eff * s_rear * h_ratio -> AUTOMATICALLY ZERO when s_rear -> 0!
            dyaw_ack = kappa_eff * s_rear * h_ratio
            chord_r = s_rear * sinc_rad(0.5 * dyaw_ack)
            t_dir_r = kin.rear_chord_yaw + 0.5 * kin.dyaw_latest_rad + 0.5 * dyaw_ack

            rx_new = rx0 + chord_r * math.cos(t_dir_r)
            ry_new = ry0 + chord_r * math.sin(t_dir_r)
            nyaw = wrap_angle_rad(yaw0 + dyaw_ack)
            cx_new = rx_new + lr * math.cos(nyaw)
            cy_new = ry_new + lr * math.sin(nyaw)
            cz_new = z0 + kin.vz_damped_mps * h
            pred_rot = _apply_yaw_delta(kin.last_rot, dyaw_ack)
            om_eff = kappa_eff * vr_end * h_ratio
            cov = _propagate_mode_cov_to_horizon(P0, h, t_dir_r, vr_end, om_eff, prior, "ackermann")
            return _ModeRolloutPoint(
                center_xyz=(cx_new, cy_new, cz_new),
                size_wlh=kin.last_wlh,
                rotation_wxyz=pred_rot,
                yaw_rad=nyaw,
                v_mps=vr_end,
                omega_rps=om_eff,
                accel_mps2=a0 * math.exp(-h / cfg.accel_decay_tau_s),
                vz_mps=kin.vz_damped_mps,
                cov_6x6=cov,
            )

        # Non-convex / straight Ackermann rollout (crab-angle guard locks translation along travel chord!)
        gentle_lim = math.radians(cfg.gentle_yaw_cont_max_deg_s)
        dyaw_lin = kin.omega_rps * _effective_yaw_horizon(h_act, 1.5, 1.0) if (
            abs(kin.omega_rps) <= gentle_lim and not kin.is_oscillating_jitter and s_rear > 0.0
        ) else 0.0
        px = x0 + s_rear * math.cos(kin.chord_yaw)
        py = y0 + s_rear * math.sin(kin.chord_yaw)
        pz = z0 + kin.vz_damped_mps * h
        pred_rot = _apply_yaw_delta(kin.last_rot, dyaw_lin)
        nyaw = wrap_angle_rad(yaw0 + dyaw_lin)
        cov = _propagate_mode_cov_to_horizon(P0, h, kin.chord_yaw, vr_end, dyaw_lin / max(h, 0.1), prior, "ackermann")
        return _ModeRolloutPoint(
            center_xyz=(px, py, pz),
            size_wlh=kin.last_wlh,
            rotation_wxyz=pred_rot,
            yaw_rad=nyaw,
            v_mps=vr_end,
            omega_rps=dyaw_lin / max(h, 1e-3),
            accel_mps2=a0 * math.exp(-h / cfg.accel_decay_tau_s),
            vz_mps=kin.vz_damped_mps,
            cov_6x6=cov,
        )

    raise InvalidSegmentError("unsupported_method", f"Unknown mode={mode!r}")


# ---------------------------------------------------------------------------
# Six-Mode Interacting Multiple Model (IMM) Filter Over Causal History
# ---------------------------------------------------------------------------


def _transition_matrix_6x6(dt_s: float, prior: ClassKinematicPrior) -> list[list[float]]:
    """Continuous-time-scaled Markov mode transition matrix Pi(dt) for {stat, cv, ca, ctrv, ctra, ack}."""
    # Stay probability ~ 0.88 at dt=0.5s, relaxing smoothly with dt
    p_stay = max(0.58, math.exp(-0.26 * max(0.05, min(4.0, dt_s))))
    rem = 1.0 - p_stay
    base_priors = list(prior.prior_mode_probs)
    mat: list[list[float]] = []
    for i in range(6):
        other_sum = sum(base_priors[j] for j in range(6) if j != i)
        row: list[float] = []
        for j in range(6):
            if i == j:
                row.append(p_stay)
            else:
                w = (base_priors[j] / other_sum) if other_sum > 1e-9 else (1.0 / 5.0)
                row.append(rem * w)
        mat.append(row)
    return mat


def _run_causal_imm_mode_probabilities(
    anchors: Sequence[AnchorBox],
    aux_obs: Sequence[CausalObservation],
    kin: _CausalKinematicsSummary,
    prior: ClassKinematicPrior,
    cfg: MotionModelConfig,
) -> tuple[tuple[float, float, float, float, float, float], list[list[list[float]]]]:
    """Run sequential 6-mode IMM interaction + EKF innovation likelihood updates across causal history.

    Returns:
      - Posterior mode probability vector mu_K over IMM_MODES = (stationary, cv, ca, ctrv, ctra, ackermann)
      - Mode-conditioned 6x6 posterior covariances P_{K|K}^{(j)}
    """
    used = kin.used_anchors
    mu = list(prior.prior_mode_probs)
    s_mu = sum(mu)
    mu = [m / s_mu for m in mu]

    base_covs = [_build_mode_base_cov_6x6(kin, prior, m) for m in IMM_MODES]

    if len(used) == 1:
        if not kin.has_aux_velocity:
            # 1-anchor without auxiliary velocity: stationary mode dominates, others carry high uncertainty
            mu = [0.75, 0.15, 0.02, 0.04, 0.01, 0.03 if prior.rear_axle_ratio > 0 else 0.0]
            sm = sum(mu)
            return tuple(m / sm for m in mu), base_covs  # type: ignore[return-value]

    # Sequential EKF-IMM filtering when >= 3 causal anchors exist:
    # At each prefix k = 2 .. len(used)-1, predict anchor[k] from prefix used[:k] under each mode,
    # compute 4D innovation e_k = [dx, dy, dz, dyaw], innovation covariance S_k = H P_{k|k-1} H^T + R_k,
    # and update Markov-mixed mode probabilities via Gaussian likelihood Lambda_k^{(j)}!
    R_meas = (0.025**2, 0.025**2, 0.020**2, math.radians(1.5) ** 2)

    if len(used) >= 3:
        start_k = max(2, len(used) - 5)
        for k in range(start_k, len(used)):
            prefix = used[:k]
            target_anc = used[k]
            dt_k = (target_anc.timestamp_us - prefix[-1].timestamp_us) / _US_TO_S
            if dt_k < cfg.min_anchor_dt_s:
                continue

            # 1. Markov Interaction / Mixing probabilities c_j
            pi_mat = _transition_matrix_6x6(dt_k, prior)
            c_bar = [0.0] * 6
            for j in range(6):
                c_bar[j] = max(1e-9, sum(pi_mat[i][j] * mu[i] for i in range(6)))

            # 2. Mode-conditioned prediction from prefix -> target_anc & likelihood evaluation
            kin_pre = _extract_causal_kinematics(
                prefix, (), prior, cfg, denoise=cfg.noise_aware_denoise
            )
            obs_yaw = float(yaw_from_quat(target_anc.rotation_wxyz))
            log_likes = [0.0] * 6

            for j, m_name in enumerate(IMM_MODES):
                p0_j = _build_mode_base_cov_6x6(kin_pre, prior, m_name)
                pred_j = _rollout_single_mode_at_horizon(m_name, dt_k, kin_pre, prior, cfg, p0_j)
                ex = float(target_anc.center_xyz[0]) - pred_j.center_xyz[0]
                ey = float(target_anc.center_xyz[1]) - pred_j.center_xyz[1]
                ez = float(target_anc.center_xyz[2]) - pred_j.center_xyz[2]
                eyaw = wrap_angle_rad(obs_yaw - pred_j.yaw_rad)
                err = (ex, ey, ez, eyaw)

                S_j = [
                    [
                        pred_j.cov_6x6[r][c_idx] + (R_meas[r] if r == c_idx else 0.0)
                        for c_idx in range(4)
                    ]
                    for r in range(4)
                ]
                S_inv, logdet = _inv_and_logdet_4x4(S_j)
                mah2 = 0.0
                for r in range(4):
                    for c_idx in range(4):
                        mah2 += err[r] * S_inv[r][c_idx] * err[c_idx]
                mah2 = min(36.0, max(0.0, mah2))  # Huber-like outlier floor preventing probability collapse
                log_likes[j] = -0.5 * (mah2 + logdet)

            max_ll = max(log_likes)
            unnorm = [c_bar[j] * math.exp(log_likes[j] - max_ll) for j in range(6)]
            tot_u = sum(unnorm)
            if tot_u > 1e-18:
                mu = [max(1e-4, u / tot_u) for u in unnorm]
                s_m = sum(mu)
                mu = [u / s_m for u in mu]

    # Final step regime likelihood sharpening at t_K so 2-anchor and regime-switch cases route crisply:
    # - Stationary mode gets high weight ONLY on verified oscillating tiny jitter; on moving tracks,
    #   its likelihood decays as exact Gaussian exp(-0.5 * (disp / 0.045)^2) so fast vehicles suffer
    #   ZERO stationary drag bias!
    # - CA / CTRA require valid >=1.45s cadence-gated acceleration signal; otherwise damped strongly.
    # - Ackermann requires non-holonomic wheelbase (l_r > 0); suppressed on holonomic VRUs/stationary.
    regime_mult = [1.0] * 6
    disp_latest = kin.v_xy_mps * (kin.latest_dt_s or 0.5)
    # Tight Gaussian sigma=0.008m on non-oscillating displacement prevents stationary drag on linear GT drift!
    stat_gauss_tight = math.exp(-0.5 * min(200.0, (disp_latest / 0.008) ** 2))
    stat_gauss_osc = math.exp(-0.5 * min(200.0, (disp_latest / 0.045) ** 2))
    if kin.is_oscillating_jitter and kin.is_within_stationary_envelope:
        regime_mult[0] = 4.5 * max(0.25, stat_gauss_osc)  # stationary
        regime_mult[1] = 0.6  # cv
        regime_mult[2] = 0.05
        regime_mult[3] = 0.3
        regime_mult[4] = 0.05
        regime_mult[5] = 0.1
    else:
        if disp_latest > 5e-4:
            regime_mult[0] = 0.04 * stat_gauss_tight
            # Also clear accumulated historical stationary mass when non-oscillating motion/drift is active
            if disp_latest > 0.012:
                mu[0] = min(mu[0], 0.02)
        else:
            regime_mult[0] = 4.0

        # Cadence-gated acceleration safeguard
        if abs(kin.accel_lon_mps2) < 1e-6:
            regime_mult[2] = 0.04  # ca
            regime_mult[4] = 0.04  # ctra
        else:
            regime_mult[2] = 1.60
            regime_mult[4] = 2.10 if (kin.is_convex_c_turn or abs(kin.omega_rps) > math.radians(0.25)) else 0.40

        # Turn vs straight routing
        if kin.is_convex_c_turn and prior.family != "stationary":
            regime_mult[1] = 0.04  # pure translational cv lacks yaw update on active turn
            regime_mult[3] = 2.80  # ctrv
            if prior.rear_axle_ratio > 0.0 and kin.rear_is_convex_c_turn:
                regime_mult[5] = 3.10  # ackermann bicycle
            else:
                regime_mult[5] = 0.0
        else:
            # Gentle heading continuation benefits from ctrv/ackermann gentle branch without cv zero-yaw dilution
            if abs(kin.omega_rps) > math.radians(0.25) and not kin.is_oscillating_jitter:
                regime_mult[1] = 0.18
                regime_mult[3] = 2.40
                regime_mult[5] = 2.20 if prior.rear_axle_ratio > 0.0 else 0.0
            else:
                regime_mult[1] = 1.80
                regime_mult[3] = 1.20
                regime_mult[5] = 1.10 if prior.rear_axle_ratio > 0.0 else 0.0

    if prior.rear_axle_ratio <= 0.0:
        regime_mult[5] = 0.0

    mu_final = [max(0.0, m * r) for m, r in zip(mu, regime_mult)]
    tot_f = sum(mu_final)
    if tot_f <= 1e-18:
        mu_norm = tuple(prior.prior_mode_probs)
    else:
        mu_norm = tuple(m / tot_f for m in mu_final)
    return mu_norm, base_covs  # type: ignore[return-value]


def _fuse_imm_rollouts_at_horizon(
    mode_probs: Sequence[float],
    rollouts: Sequence[_ModeRolloutPoint],
    ref_rot: QuatWXYZ,
    ref_yaw: float,
) -> _ModeRolloutPoint:
    """Moment-matched IMM fusion with circular yaw unwrapping and 6x6 spread-of-means covariance."""
    dom_idx = max(range(len(mode_probs)), key=lambda i: mode_probs[i])
    yaw_anchor = rollouts[dom_idx].yaw_rad

    fx = 0.0
    fy = 0.0
    fz = 0.0
    fw_size = 0.0
    fl_size = 0.0
    fh_size = 0.0
    unwrapped_yaws: list[float] = []
    fyaw_unwrapped = 0.0
    fv = 0.0
    fomega = 0.0
    faccel = 0.0
    fvz = 0.0

    for w, pt in zip(mode_probs, rollouts):
        fx += w * pt.center_xyz[0]
        fy += w * pt.center_xyz[1]
        fz += w * pt.center_xyz[2]
        fw_size += w * pt.size_wlh[0]
        fl_size += w * pt.size_wlh[1]
        fh_size += w * pt.size_wlh[2]
        uy = yaw_anchor + wrap_angle_rad(pt.yaw_rad - yaw_anchor)
        unwrapped_yaws.append(uy)
        fyaw_unwrapped += w * uy
        fv += w * pt.v_mps
        fomega += w * pt.omega_rps
        faccel += w * pt.accel_mps2
        fvz += w * pt.vz_mps

    fyaw = wrap_angle_rad(fyaw_unwrapped)
    dyaw_from_ref = wrap_angle_rad(fyaw - ref_yaw)
    fused_rot = _apply_yaw_delta(ref_rot, dyaw_from_ref)

    # Spread-of-means + within-mode 6x6 covariance over (x, y, z, yaw, v, omega)
    P_fused = [[0.0] * 6 for _ in range(6)]
    for w, pt, uy in zip(mode_probs, rollouts, unwrapped_yaws):
        diff = (
            pt.center_xyz[0] - fx,
            pt.center_xyz[1] - fy,
            pt.center_xyz[2] - fz,
            wrap_angle_rad(uy - fyaw_unwrapped),
            pt.v_mps - fv,
            pt.omega_rps - fomega,
        )
        for r in range(6):
            for c in range(6):
                P_fused[r][c] += w * (pt.cov_6x6[r][c] + diff[r] * diff[c])

    return _ModeRolloutPoint(
        center_xyz=(fx, fy, fz),
        size_wlh=(fw_size, fl_size, fh_size),
        rotation_wxyz=fused_rot,
        yaw_rad=fyaw,
        v_mps=fv,
        omega_rps=fomega,
        accel_mps2=faccel,
        vz_mps=fvz,
        cov_6x6=_symmetrize_6x6(P_fused),
    )


# ---------------------------------------------------------------------------
# Phase C Extrapolation Baseline (Pure-Stdlib Port of C11 Cadence-Routed CTRV/3A)
# ---------------------------------------------------------------------------


def _rollout_c11_ctrv_2a(
    h: float,
    kin: _CausalKinematicsSummary,
    prior: ClassKinematicPrior,
    P0: Sequence[Sequence[float]],
) -> _ModeRolloutPoint:
    """Exact pure-stdlib port of Phase C C11 `Causal_R3_CTRV_2A` (<0.25m->hold, <10deg->cv, else sinc arc)."""
    x0, y0, z0 = kin.last_xyz
    yaw0 = kin.last_yaw
    dt = kin.latest_dt_s
    if dt is None or dt > _MAX_GAP_S or kin.v_xy_mps > prior.max_speed_mps:
        cov = _propagate_mode_cov_to_horizon(P0, h, yaw0, 0.0, 0.0, prior, "stationary")
        return _ModeRolloutPoint(kin.last_xyz, kin.last_wlh, kin.last_rot, yaw0, 0.0, 0.0, 0.0, 0.0, cov)

    d_xy = kin.v_xy_mps * dt
    if d_xy < 0.25:
        cov = _propagate_mode_cov_to_horizon(P0, h, yaw0, 0.0, 0.0, prior, "stationary")
        return _ModeRolloutPoint(kin.last_xyz, kin.last_wlh, kin.last_rot, yaw0, 0.0, 0.0, 0.0, 0.0, cov)

    dyaw_deg = abs(math.degrees(kin.dyaw_latest_rad))
    omega_deg_s = abs(math.degrees(kin.omega_rps))
    prev_yaw = wrap_angle_rad(yaw0 - kin.dyaw_latest_rad)
    min_cos = min(
        math.cos(wrap_angle_rad(kin.chord_yaw - prev_yaw)),
        math.cos(wrap_angle_rad(kin.chord_yaw - yaw0)),
    )
    if dyaw_deg < 10.0 or dyaw_deg >= 165.0 or omega_deg_s > 45.0 or min_cos < 0.5:
        cov = _propagate_mode_cov_to_horizon(P0, h, kin.chord_yaw, kin.v_xy_mps, 0.0, prior, "cv")
        return _ModeRolloutPoint(
            (x0 + kin.vx_mps * h, y0 + kin.vy_mps * h, z0),
            kin.last_wlh,
            kin.last_rot,
            yaw0,
            kin.v_xy_mps,
            0.0,
            0.0,
            0.0,
            cov,
        )

    dyaw_h = kin.omega_rps * h
    dist = kin.v_xy_mps * h * sinc_rad(0.5 * dyaw_h)
    hdg = yaw0 + 0.5 * dyaw_h
    px = x0 + dist * math.cos(hdg)
    py = y0 + dist * math.sin(hdg)
    pred_rot = _apply_yaw_delta(kin.last_rot, dyaw_h)
    cov = _propagate_mode_cov_to_horizon(P0, h, hdg, kin.v_xy_mps, kin.omega_rps, prior, "ctrv")
    return _ModeRolloutPoint(
        (px, py, z0),
        kin.last_wlh,
        pred_rot,
        wrap_angle_rad(yaw0 + dyaw_h),
        kin.v_xy_mps,
        kin.omega_rps,
        0.0,
        0.0,
        cov,
    )


def _rollout_c11_short_history_3a(
    h: float,
    kin: _CausalKinematicsSummary,
    prior: ClassKinematicPrior,
    P0: Sequence[Sequence[float]],
    *,
    cadence_gated: bool,
) -> _ModeRolloutPoint:
    """Pure-stdlib port of C11 `Causal_ShortHistory_3A` (with C11 §6 cadence gate when `cadence_gated=True`)."""
    base_pt = _rollout_c11_ctrv_2a(h, kin, prior, P0)
    used = kin.used_anchors
    dt = kin.latest_dt_s
    if len(used) < 3 or dt is None or ( dt * kin.v_xy_mps ) < 0.25:
        return base_pt
    if cadence_gated and dt < 1.45:
        # C11 recommendation: route dense <1.5s steps to R3_CTRV_2A to prevent -6.56pp noise amplification
        return base_pt

    # 3-anchor EW speed regression from C11
    segs: list[tuple[float, float]] = []
    t_last_s = used[-1].timestamp_us / _US_TO_S
    for idx in range(max(1, len(used) - 2), len(used)):
        a0, a1 = used[idx - 1], used[idx]
        dti = (a1.timestamp_us - a0.timestamp_us) / _US_TO_S
        di = math.hypot(
            float(a1.center_xyz[0]) - float(a0.center_xyz[0]),
            float(a1.center_xyz[1]) - float(a0.center_xyz[1]),
        )
        t_mid = 0.5 * ((a0.timestamp_us + a1.timestamp_us) / _US_TO_S) - t_last_s
        segs.append((t_mid, di / dti))
    ws = [math.exp(tm / 2.0) for tm, _ in segs]
    sw = sum(ws)
    tb = sum(w * tm for w, (tm, _) in zip(ws, segs)) / sw
    vb = sum(w * vv for w, (_, vv) in zip(ws, segs)) / sw
    den = sum(w * (tm - tb) ** 2 for w, (tm, _) in zip(ws, segs))
    a_raw = (sum(w * (tm - tb) * (vv - vb) for w, (tm, vv) in zip(ws, segs)) / den) if den > 1e-9 else 0.0
    if abs(a_raw) < 0.5:
        return base_pt
    a_eff = max(-2.5, min(2.5, 0.5 * a_raw))
    v_cut = max(0.0, kin.v_xy_mps + 0.5 * a_eff * dt)
    if a_eff < -1e-9:
        h_eff = min(h, v_cut / (-a_eff))
        dist = max(0.0, v_cut * h_eff + 0.5 * a_eff * h_eff * h_eff)
    else:
        h_eff = h
        dist = max(0.0, v_cut * h + 0.5 * a_eff * h * h)

    x0, y0, z0 = kin.last_xyz
    yaw0 = kin.last_yaw
    is_turn = abs(math.degrees(kin.dyaw_latest_rad)) >= 10.0 and abs(math.degrees(kin.omega_rps)) <= 45.0
    if is_turn:
        dyaw_h = kin.omega_rps * h_eff
        arc_d = dist * sinc_rad(0.5 * dyaw_h)
        hdg = yaw0 + 0.5 * dyaw_h
        px, py = x0 + arc_d * math.cos(hdg), y0 + arc_d * math.sin(hdg)
        rot = _apply_yaw_delta(kin.last_rot, dyaw_h)
        nyaw = wrap_angle_rad(yaw0 + dyaw_h)
    else:
        ux = kin.vx_mps / max(kin.v_xy_mps, 1e-9)
        uy = kin.vy_mps / max(kin.v_xy_mps, 1e-9)
        px, py = x0 + dist * ux, y0 + dist * uy
        rot = kin.last_rot
        nyaw = yaw0
    return _ModeRolloutPoint(
        (px, py, z0),
        kin.last_wlh,
        rot,
        nyaw,
        max(0.0, v_cut + a_eff * h_eff),
        kin.omega_rps if is_turn else 0.0,
        a_eff,
        0.0,
        base_pt.cov_6x6,
    )


# ---------------------------------------------------------------------------
# Footprint-Normalized Analytical Uncertainty & Observation Quality
# ---------------------------------------------------------------------------


def compute_footprint_uncertainty_metrics(
    cov_6x6: Sequence[Sequence[float]],
    size_wlh: Vec3,
    yaw_rad: float,
) -> tuple[float, float, float, float, float, float, float]:
    """Compute (sigma_pos, sigma_lon, sigma_lat, sigma_z, sigma_yaw_rad, u_footprint, p_iou_ge_095).

    Directly maps the 6x6 state covariance `(x, y, z, yaw, v, omega)` into the object-local cuboid
    error budget for unrounded `3D IoU >= 0.95` (single-DOF budget S_a / 39).
    """
    W = max(0.15, float(size_wlh[0]))
    L = max(0.15, float(size_wlh[1]))
    H = max(0.15, float(size_wlh[2]))

    pxx = max(1e-12, float(cov_6x6[0][0]))
    pxy = float(cov_6x6[0][1])
    pyy = max(1e-12, float(cov_6x6[1][1]))
    pzz = max(1e-12, float(cov_6x6[2][2]))
    pww = max(1e-12, float(cov_6x6[3][3]))

    c = math.cos(yaw_rad)
    s = math.sin(yaw_rad)
    var_lon = max(1e-12, c * c * pxx + 2.0 * c * s * pxy + s * s * pyy)
    var_lat = max(1e-12, s * s * pxx - 2.0 * c * s * pxy + c * c * pyy)

    sigma_lon = math.sqrt(var_lon)
    sigma_lat = math.sqrt(var_lat)
    sigma_z = math.sqrt(pzz)
    sigma_pos = math.sqrt(pxx + pyy + pzz)
    sigma_yaw = math.sqrt(pww)

    # Single-DOF 0.95 tolerances: L/39, W/39, H/39, and 8 / (39 * (L/W + W/L))
    tol_lon = L / 39.0
    tol_lat = W / 39.0
    tol_z = H / 39.0
    aspect_sum = (L / W) + (W / L)
    tol_yaw = 8.0 / (39.0 * aspect_sum)

    u_footprint = math.sqrt(
        (sigma_lon / tol_lon) ** 2
        + (sigma_lat / tol_lat) ** 2
        + (sigma_z / tol_z) ** 2
        + (sigma_yaw / tol_yaw) ** 2
    )

    # First-order fractional IoU deficit E = (2/L)|dx_l| + (2/W)|dy_l| + (2/H)|dz| + 0.25*(L/W + W/L)|dyaw|
    c_lon = 2.0 / L
    c_lat = 2.0 / W
    c_z = 2.0 / H
    c_yaw = 0.25 * aspect_sum

    k_mean = math.sqrt(2.0 / math.pi)
    k_var = 1.0 - (2.0 / math.pi)

    mu_e = k_mean * (c_lon * sigma_lon + c_lat * sigma_lat + c_z * sigma_z + c_yaw * sigma_yaw)
    var_e = k_var * (
        (c_lon * sigma_lon) ** 2
        + (c_lat * sigma_lat) ** 2
        + (c_z * sigma_z) ** 2
        + (c_yaw * sigma_yaw) ** 2
    )
    sigma_e = math.sqrt(max(1e-16, var_e))
    z_score = (_TAU_IOU_095 - mu_e) / sigma_e
    p_iou_095 = max(0.0, min(1.0, _normal_cdf(z_score)))
    return sigma_pos, sigma_lon, sigma_lat, sigma_z, sigma_yaw, u_footprint, p_iou_095


def _build_observation_quality_report(
    kin: _CausalKinematicsSummary,
    aux_obs: Sequence[CausalObservation],
    mode_probs: Mapping[str, float],
) -> ObservationQualityReport:
    n_anc = len(kin.used_anchors)
    n_aux = len(aux_obs)
    probs = [p for p in mode_probs.values() if p > 1e-12]
    if len(probs) <= 1:
        ent_norm = 0.0
    else:
        ent = -sum(p * math.log(p) for p in probs)
        ent_norm = max(0.0, min(1.0, ent / math.log(len(IMM_MODES))))

    hist_score = min(1.0, (n_anc - 1) / 3.0) if n_anc >= 2 else (0.35 if kin.has_aux_velocity else 0.15)
    cad_score = kin.cadence_regularity if n_anc >= 2 else 0.2
    jit_score = math.exp(-kin.jitter_residual_m / 0.08)
    ent_score = 1.0 - 0.5 * ent_norm
    q_score = max(0.0, min(1.0, 0.35 * hist_score + 0.20 * cad_score + 0.25 * jit_score + 0.20 * ent_score))

    return ObservationQualityReport(
        n_confirmed_anchors=n_anc,
        n_auxiliary_observations=n_aux,
        history_span_s=kin.history_span_s,
        latest_dt_s=kin.latest_dt_s or 0.0,
        cadence_regularity=kin.cadence_regularity,
        jitter_residual_m=kin.jitter_residual_m,
        mode_entropy_norm=ent_norm,
        quality_score=q_score,
    )


# ---------------------------------------------------------------------------
# Unified Causal Motion Prediction Engine
# ---------------------------------------------------------------------------


def predict_causal_motion_with_diagnostics(
    anchors: Sequence[AnchorBox],
    targets: Sequence[TargetQuery],
    *,
    method: str = "imm_adaptive",
    cutoff_timestamp_us: int | None = None,
    category_name: str | None = None,
    causal_observations: Sequence[CausalObservation | Mapping[str, Any]] | None = None,
    config: MotionModelConfig = DEFAULT_MOTION_MODEL_CONFIG,
) -> ForwardPredictionResult:
    """Run causal motion estimation, forward rollout, 6x6 covariance, and adaptive horizon stopping."""
    last, prev, effective_cutoff = validate_strict_causal_inputs(
        anchors,
        targets,
        method,
        cutoff_timestamp_us,
    )
    prior = resolve_class_kinematic_prior(category_name)
    aux_valid = _filter_and_validate_auxiliary_observations(causal_observations, effective_cutoff)
    # Wave 4A noise-aware causal denoising: verified-clean histories are returned bit-exactly;
    # human-click-noisy histories get robust multi-anchor WLS velocity/yaw-rate re-estimation.
    kin = _extract_causal_kinematics(
        anchors, aux_valid, prior, config, denoise=config.noise_aware_denoise
    )

    if not targets:
        empty_probs = {m: p for m, p in zip(IMM_MODES, prior.prior_mode_probs)}
        obs_q = _build_observation_quality_report(kin, aux_valid, empty_probs)
        return ForwardPredictionResult(
            proposals=[],
            diagnostics=[],
            observation_quality=obs_q,
            recommended_stop_horizon_idx=0,
            recommended_stop_horizon_s=0.0,
            branch="forward",
            cutoff_timestamp_us=effective_cutoff,
            category_family=prior.family,
        )

    canonical_method = "cv" if method == "cv_3d" else method
    is_imm_selector = canonical_method in ("imm", "imm_adaptive", "auto", "adaptive")

    if is_imm_selector:
        mu_vec, base_covs = _run_causal_imm_mode_probabilities(anchors, aux_valid, kin, prior, config)
        mode_probs_map = {m: float(p) for m, p in zip(IMM_MODES, mu_vec)}
    else:
        single_m = canonical_method if canonical_method in IMM_MODES else "cv"
        if canonical_method in ("hold", "stationary"):
            single_m = "stationary"
        mode_probs_map = {m: (1.0 if m == single_m else 0.0) for m in IMM_MODES}
        mu_vec = tuple(mode_probs_map[m] for m in IMM_MODES)  # type: ignore[assignment]
        base_covs = [_build_mode_base_cov_6x6(kin, prior, m) for m in IMM_MODES]

    obs_quality = _build_observation_quality_report(kin, aux_valid, mode_probs_map)
    dom_mode = max(mode_probs_map.items(), key=lambda kv: kv[1])[0]

    # Check single-anchor / tiny-dt fallback diagnostics
    has_two = prev is not None
    dt_two = ((last.timestamp_us - prev.timestamp_us) / _US_TO_S) if prev is not None else None
    tiny_dt = dt_two is not None and dt_two < config.min_anchor_dt_s

    proposals: list[ProposalBox] = []
    diagnostics: list[ForwardHorizonDiagnostic] = []
    recommended_stop_idx = 0
    recommended_stop_s = 0.0
    stopped_already = False

    last_stopped_center = kin.last_xyz
    last_stopped_rot = kin.last_rot
    last_stopped_size = kin.last_wlh

    for h_idx, target in enumerate(targets, start=1):
        h_s = (target.timestamp_us - last.timestamp_us) / _US_TO_S

        fallback_reason: str | None = None
        actual_used = canonical_method

        if canonical_method == "hold":
            pt = _rollout_single_mode_at_horizon("stationary", h_s, kin, prior, config, base_covs[0])
            pt = _ModeRolloutPoint(
                kin.last_xyz,
                kin.last_wlh,
                kin.last_rot,
                kin.last_yaw,
                0.0,
                0.0,
                0.0,
                0.0,
                pt.cov_6x6,
            )
            actual_used = "hold"
            anc_tokens = (last.sample_token,)
            anc_indices = (last.frame_index,)
            anc_gap = None
        elif canonical_method == "studio_gated_cv":
            if prev is None:
                pt = _rollout_single_mode_at_horizon("stationary", h_s, kin, prior, config, base_covs[0])
                pt = _ModeRolloutPoint(kin.last_xyz, kin.last_wlh, kin.last_rot, kin.last_yaw, 0.0, 0.0, 0.0, 0.0, pt.cov_6x6)
                actual_used = "hold"
                fallback_reason = "insufficient_history"
                anc_tokens = (last.sample_token,)
                anc_indices = (last.frame_index,)
                anc_gap = None
            else:
                assert dt_two is not None
                dx2 = float(last.center_xyz[0]) - float(prev.center_xyz[0])
                dy2 = float(last.center_xyz[1]) - float(prev.center_xyz[1])
                sp2 = math.hypot(dx2, dy2) / max(dt_two, 1e-12)
                allowed = (
                    config.min_anchor_dt_s <= dt_two <= config.max_anchor_gap_s
                    and _STUDIO_GATED_MIN_SPEED_MPS <= sp2 <= prior.max_speed_mps
                )
                if allowed:
                    vx2, vy2 = dx2 / dt_two, dy2 / dt_two
                    cov2 = _propagate_mode_cov_to_horizon(base_covs[1], h_s, math.atan2(dy2, dx2), sp2, 0.0, prior, "cv")
                    pt = _ModeRolloutPoint(
                        (kin.last_xyz[0] + vx2 * h_s, kin.last_xyz[1] + vy2 * h_s, kin.last_xyz[2]),
                        kin.last_wlh,
                        kin.last_rot,
                        kin.last_yaw,
                        sp2,
                        0.0,
                        0.0,
                        0.0,
                        cov2,
                    )
                    actual_used = "cv"
                    anc_tokens = (prev.sample_token, last.sample_token)
                    anc_indices = (prev.frame_index, last.frame_index)
                    anc_gap = dt_two
                else:
                    pt = _rollout_single_mode_at_horizon("stationary", h_s, kin, prior, config, base_covs[0])
                    pt = _ModeRolloutPoint(kin.last_xyz, kin.last_wlh, kin.last_rot, kin.last_yaw, 0.0, 0.0, 0.0, 0.0, pt.cov_6x6)
                    actual_used = "hold"
                    fallback_reason = "tiny_anchor_dt" if tiny_dt else "below_studio_speed_gate"
                    anc_tokens = (prev.sample_token, last.sample_token)
                    anc_indices = (prev.frame_index, last.frame_index)
                    anc_gap = dt_two
        elif tiny_dt:
            pt = _rollout_single_mode_at_horizon("stationary", h_s, kin, prior, config, base_covs[0])
            pt = _ModeRolloutPoint(kin.last_xyz, kin.last_wlh, kin.last_rot, kin.last_yaw, 0.0, 0.0, 0.0, 0.0, pt.cov_6x6)
            actual_used = "hold"
            fallback_reason = "tiny_anchor_dt"
            anc_tokens = (prev.sample_token, last.sample_token) if prev is not None else (last.sample_token,)
            anc_indices = (prev.frame_index, last.frame_index) if prev is not None else (last.frame_index,)
            anc_gap = dt_two
        elif not has_two and not kin.has_aux_velocity and canonical_method != "stationary":
            pt = _rollout_single_mode_at_horizon("stationary", h_s, kin, prior, config, base_covs[0])
            pt = _ModeRolloutPoint(kin.last_xyz, kin.last_wlh, kin.last_rot, kin.last_yaw, 0.0, 0.0, 0.0, 0.0, pt.cov_6x6)
            actual_used = "hold"
            fallback_reason = "insufficient_history"
            anc_tokens = (last.sample_token,)
            anc_indices = (last.frame_index,)
            anc_gap = None
        elif canonical_method == "c11_ctrv_2a":
            pt = _rollout_c11_ctrv_2a(h_s, kin, prior, base_covs[3])
            actual_used = "c11_ctrv_2a"
            anc_tokens = kin.anchor_sample_tokens[-2:]
            anc_indices = kin.anchor_frame_indices[-2:]
            anc_gap = kin.latest_dt_s
        elif canonical_method in ("c11_short_history_3a", "phase_c_extrap"):
            pt = _rollout_c11_short_history_3a(
                h_s,
                kin,
                prior,
                base_covs[4],
                cadence_gated=(canonical_method == "phase_c_extrap"),
            )
            actual_used = canonical_method
            anc_tokens = kin.anchor_sample_tokens
            anc_indices = kin.anchor_frame_indices
            anc_gap = kin.latest_dt_s
        elif is_imm_selector:
            rollouts = [
                _rollout_single_mode_at_horizon(m_name, h_s, kin, prior, config, base_covs[j])
                for j, m_name in enumerate(IMM_MODES)
            ]
            pt = _fuse_imm_rollouts_at_horizon(mu_vec, rollouts, kin.last_rot, kin.last_yaw)
            actual_used = "imm_adaptive" if canonical_method in ("imm_adaptive", "auto", "adaptive") else "imm"
            anc_tokens = kin.anchor_sample_tokens
            anc_indices = kin.anchor_frame_indices
            anc_gap = kin.latest_dt_s
        else:
            m_idx = IMM_MODES.index(canonical_method)
            pt = _rollout_single_mode_at_horizon(canonical_method, h_s, kin, prior, config, base_covs[m_idx])
            actual_used = "cv_3d" if method == "cv_3d" else canonical_method
            if canonical_method in ("ca", "ctra", "stationary"):
                anc_tokens = kin.anchor_sample_tokens
                anc_indices = kin.anchor_frame_indices
            else:
                anc_tokens = kin.anchor_sample_tokens[-2:] if len(kin.anchor_sample_tokens) >= 2 else kin.anchor_sample_tokens
                anc_indices = kin.anchor_frame_indices[-2:] if len(kin.anchor_frame_indices) >= 2 else kin.anchor_frame_indices
            anc_gap = kin.latest_dt_s

        sig_pos, sig_lon, sig_lat, sig_z, sig_yaw, u_fp, p_095 = compute_footprint_uncertainty_metrics(
            pt.cov_6x6,
            pt.size_wlh,
            pt.yaw_rad,
        )

        if not stopped_already and p_095 >= config.stop_prob_iou_095_threshold and fallback_reason is None:
            recommended_stop_idx = h_idx
            recommended_stop_s = h_s
            is_stopped = False
        else:
            stopped_already = True
            is_stopped = True

        if is_stopped and config.halt_propagation_on_adaptive_stop:
            pred_center = last_stopped_center
            pred_rot = last_stopped_rot
            pred_size = last_stopped_size
            fb_out = fallback_reason or "adaptive_horizon_stopped"
        else:
            pred_center = pt.center_xyz
            pred_rot = pt.rotation_wxyz
            pred_size = pt.size_wlh
            last_stopped_center = pred_center
            last_stopped_rot = pred_rot
            last_stopped_size = pred_size
            fb_out = fallback_reason

        needs_rev = (
            is_stopped
            or fallback_reason is not None
            or p_095 < config.review_prob_iou_095_threshold
            or h_idx >= 2
        )

        proposals.append(
            ProposalBox(
                scene_token=target.scene_token,
                frame_index=target.frame_index,
                sample_token=target.sample_token,
                timestamp_us=target.timestamp_us,
                track_id=target.track_id,
                center_xyz=pred_center,
                size_wlh=pred_size,
                rotation_wxyz=pred_rot,
                branch="forward",
                method_requested=method,
                method_used=actual_used,
                fallback_reason=fb_out,
                anchor_sample_tokens=anc_tokens,
                anchor_frame_indices=anc_indices,
                horizon_s=h_s,
                anchor_gap_s=anc_gap,
                approved=False,
                needs_review=needs_rev,
            )
        )
        diagnostics.append(
            ForwardHorizonDiagnostic(
                horizon_idx=h_idx,
                frame_index=target.frame_index,
                sample_token=target.sample_token,
                timestamp_us=target.timestamp_us,
                horizon_s=h_s,
                method_used=actual_used,
                dominant_mode=dom_mode,
                mode_probabilities=dict(mode_probs_map),
                state_xyz_yaw_v_omega=(
                    pred_center[0],
                    pred_center[1],
                    pred_center[2],
                    pt.yaw_rad,
                    pt.v_mps,
                    pt.omega_rps,
                ),
                accel_lon_mps2=pt.accel_mps2,
                vz_mps=pt.vz_mps,
                covariance_6x6=_to_mat6x6_tuple(pt.cov_6x6),
                sigma_pos_m=sig_pos,
                sigma_lon_m=sig_lon,
                sigma_lat_m=sig_lat,
                sigma_z_m=sig_z,
                sigma_yaw_rad=sig_yaw,
                sigma_yaw_deg=math.degrees(sig_yaw),
                footprint_norm_uncertainty=u_fp,
                p_iou_ge_095=p_095,
                observation_quality_score=obs_quality.quality_score,
                adaptive_stopped=is_stopped,
                needs_review=needs_rev,
                sensor_assist_info=None,
            )
        )

    return ForwardPredictionResult(
        proposals=proposals,
        diagnostics=diagnostics,
        observation_quality=obs_quality,
        recommended_stop_horizon_idx=recommended_stop_idx,
        recommended_stop_horizon_s=recommended_stop_s,
        branch="forward",
        cutoff_timestamp_us=effective_cutoff,
        category_family=prior.family,
    )
