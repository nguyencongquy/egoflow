"""Separated latent motion state and scan-only annotation geometry."""

from dataclasses import dataclass
import numpy as np
import math
from scipy.spatial import cKDTree
from .motion import R, turn, yaw, quat_mul, quat_from_yaw, forecast, ground
from .policy import local_xyz, enclosing, support, delta, gaps, half, rot
from . import proposal as v5


def registered_shift(a, b, A, B):
    """Translation-only robust ICP. Anchor orientation fixes rotational ambiguity."""
    d = np.subtract(b[0], a[0])
    if min(len(A), len(B)) < 6:
        return d, 0.0
    t = rot(b[2]).dot(rot(a[2]).T)
    src = np.einsum("ni,ji->nj", A - a[0], t) + a[0]
    tree = cKDTree(B)

    def fit(start):
        u = np.array(start, dtype=float, copy=True)
        for _ in range(6):
            v = src + u
            err, j = tree.query(v)
            keep = err < 0.48
            if keep.sum() < 4:
                break
            step = np.median(B[j[keep]] - v[keep], axis=0)
            u += step
            if np.linalg.norm(step) < 0.005:
                break
        x = tree.query(src + u)[0]
        y = cKDTree(src + u).query(B)[0]
        return u, float(
            0.5
            * (np.exp(-((x / 0.22) ** 2)).mean() + np.exp(-((y / 0.22) ** 2)).mean())
        )

    choices = [fit(d)]
    if np.linalg.norm(d) < 2.7:
        choices.append(fit(np.zeros(3)))
    # Stable longitudinal faces can disambiguate visible-center changes.
    diff = half(b) - half(a)
    if abs(diff[0]) > 0.14:
        for sign in [-1, 1]:
            choices.append(fit(d + sign * rot(b[2])[:, 0] * diff[0]))
    return max(choices, key=lambda z: z[1])


@dataclass(frozen=True)
class State:
    origin: tuple
    shift: tuple
    angle: float
    seconds: float
    quality: float
    fixed: bool

    def center(self, t):
        return np.asarray(self.origin) + np.asarray(self.shift) * (t / self.seconds)

    def velocity(self):
        return np.asarray(self.shift) / self.seconds


def state(a, b, dt, p0, p1, cat):
    if dt <= 0:
        raise ValueError("Non-monotonic timestamps")
    A = p0[support(a, p0)]
    B = p1[support(b, p1)]
    raw = np.subtract(b[0], a[0])
    w = turn(yaw(b[2]) - yaw(a[2]))
    u, q = registered_shift(a, b, A, B)
    ped = cat.startswith("human")
    close = 0.0
    if min(len(A), len(B)) >= 6:
        close = min(
            (cKDTree(A).query(B)[0] < 0.28).mean(),
            (cKDTree(B).query(A)[0] < 0.28).mean(),
        )
    fixed = bool(
        abs(w) < 0.09
        and np.linalg.norm(raw[:2]) < 2.6
        and (close > 0.48 or (q > 0.38 and np.linalg.norm(u[:2]) < 0.16))
        and (not ped or np.linalg.norm(raw[:2]) < 0.16)
    )
    if fixed:
        u = np.zeros(3)
        w = 0.0
    elif q < 0.28 or np.linalg.norm(u - raw) > 1.8 or ped:
        u = raw
    else:
        u = q * u + (1 - q) * raw
    return State(tuple(a[0]), tuple(u), float(w), dt, q, fixed)


def predict_unseen(a, b, S, h, cat):
    """No target XYZ. A future prior is never a confirmed annotation."""
    if S.fixed:
        return b
    d = np.array(S.shift)
    speed = np.linalg.norm(d[:2]) / S.seconds
    if speed < 1.5 or (h < 0.60 and speed < 4) or cat.startswith("human"):
        return forecast(a, b, S.seconds, h, cat)
    d[2] = np.clip(d[2], -0.06 * np.linalg.norm(d[:2]), 0.06 * np.linalg.norm(d[:2]))
    w = np.clip(S.angle / S.seconds, -0.55, 0.55)
    if abs(w) < 0.04:
        w = 0.0
    axis = R(yaw(b[2]) - 0.5 * w * S.seconds)
    v = axis.T.dot(d) / S.seconds
    if v[0] > 0 and abs(v[1]) < 0.35 * v[0]:
        v[1] *= 0.35
    duration = 7.5 if speed > 4 else 2.4
    travel = -duration * math.expm1(-h / duration)
    theta = w * min(1.6, h)
    shift = R(0.5 * (theta + w * S.seconds)).dot(axis.dot(v)) * travel
    return (
        tuple(np.array(b[0]) + shift),
        b[1],
        tuple(quat_mul(quat_from_yaw(theta), b[2])),
    )


def fit_anchor(b, p, cat):
    """Only return previews. Preserve originals with measured support."""
    from .policy import suggest as candidate

    x, msg = candidate(b, p, cat)
    if msg != "Preview fit":
        return b, msg
    m, n = support(b, p), support(x, p)
    shared = (m & n).sum()
    if shared >= 0.60 * n.sum() and delta(x, b)[0] <= 0.5:
        return x, msg
    # Reconsider clipped faces only where the same scan supports a coherent
    # group across the old boundary. Dimension and shift guards limit ID swaps.
    if (
        shared >= 0.75 * m.sum()
        and shared >= 0.48 * n.sum()
        and shared >= 14
        and delta(x, b)[0] <= 0.5
        and delta(x, b)[1] <= 10
    ):
        q = local_xyz(p[n], b)
        if np.max(abs(q) - half(b)) < 0.85:
            return x, msg
    return b, "Reselect cluster and keep anchor"


def measured(b, p, a, c, cat, S, t, prior):
    """Candidate from global pose and anchor surfaces. Only current XYZ supplies extents."""
    x, status = prior
    if S is None or abs(S.angle) > 0.13:
        return prior
    ped = cat.startswith("human")
    if not S.fixed and S.quality < 0.34:
        return prior
    if not S.fixed and np.linalg.norm(S.shift) > 3 and status == "scan":
        return prior
    if status == "scan" and support(x, p).sum() >= 55 and delta(x, b)[0] < 0.5:
        return prior
    # Transport support bounds from both observations into the latent coordinate frame.
    O = S.center(t)
    M = rot(b[2])
    q = np.einsum("ni,ij->nj", p - O, M)
    offset = np.array(
        [
            M.T.dot(np.subtract(a[0], S.origin)),
            M.T.dot(np.subtract(c[0], S.center(S.seconds))),
        ]
    )
    ext = np.array([half(a), half(c)])
    lo = (offset - ext).min(0)
    hi = (offset + ext).max(0)
    if np.max(hi - lo) > 15:
        return prior
    extra = np.array([0.13, 0.1, 0.10]) if ped else np.array([0.19, 0.12, 0.16])
    take = ((q >= lo - extra) & (q <= hi + extra)).all(1) & (q[:, 2] >= lo[2] - 0.055)
    if take.sum() < 6:
        return prior
    # Reject isolated background outside the anchor envelope.
    v = p[take]
    qq = q[take]
    core = ((qq >= lo - 0.05) & (qq <= hi + 0.05)).all(1)
    if core.sum() >= 6:
        same = cKDTree(v[core]).query(v)[0] < (0.23 if ped else 0.55)
        v = v[same]
    y = enclosing(v, b)
    if y is None or delta(y, b)[0] > (0.5 if ped else 1.65):
        return prior
    if status == "scan":
        m = support(x, p)
        n = support(y, p)
        common = (m & n).sum()
        if delta(y, b)[0] > 0.35 and delta(y, b)[0] > delta(x, b)[0] + 0.18:
            return prior
        if common >= 0.94 * max(m.sum(), n.sum()) and delta(x, b)[1] < 3:
            return prior
        if common < 0.4 * m.sum() and delta(x, b)[0] < 0.5:
            return prior
        if n.sum() < 0.65 * m.sum() and delta(x, b)[0] < 0.65:
            return prior
        if not S.fixed and delta(x, b)[0] < 0.40:
            return prior
    return y, "scan"


def interval(b, p, a, c, cat, S, t):
    return measured(b, p, a, c, cat, S, t, v5.between(b, p, cat, a, c))


def update(a, b, S, t, cat, p, existing=None):
    initial = (
        existing if existing is not None else v5.advance(a, b, S.seconds, t, cat, p)
    )
    if initial[1] == "scan":
        return initial
    prior = predict_unseen(a, b, S, t, cat)
    raw = v5.refine(prior, p, cat)
    if S.fixed:
        return measured(b, p, a, b, cat, S, S.seconds + t, raw)
    return raw
