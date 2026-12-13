"""LiDAR only. The caller owns confirmed anchors. All outputs are proposals."""

import numpy as np
from scipy.spatial import cKDTree
from .assistant3d import rot, half
from .old import support, delta, refine, advance, yaw, R
from . import old


def local_xyz(p, b):
    return np.einsum("ni,ij->nj", p - b[0], rot(b[2]))


def enclosing(points, base):
    if len(points) < 6:
        return None
    q = local_xyz(points, base)
    size = np.ptp(q, axis=0)
    if min(size) < 0.08:
        return None
    c = base[0] + rot(base[2]).dot((q.min(0) + q.max(0)) / 2)
    return tuple(c), tuple(size[[1, 0, 2]] + 0.008), base[2]


def gaps(b, p):
    q = local_xyz(p[support(b, p)], b)
    if not len(q):
        return np.full(6, 99.0)
    return np.r_[half(b) - q.max(0), half(b) + q.min(0)]


def suggest(b, p, cat):
    # Keep an already supported drawing. No assumption that a cuboid should
    # reach unseen faces. Rejected proposals never mutate the supplied box.
    g = gaps(b, p)
    if np.max(g) <= 0.10 or (g <= 0.065).sum() >= 5 and max(g) < 0.16:
        return b, "Keep well-fitted anchor"
    x, why = old.suggest(b, p, cat)
    if why != "Preview fit":
        return b, why
    m = support(b, p)
    n = support(x, p)
    # Protect against a competing cluster or loss of a visible face.
    if (m & n).sum() < 0.45 * m.sum() or (m & n).sum() < 7 or max(gaps(x, p)) > 0.10:
        return b, "Reselect cluster"
    return x, why


def persistent(b, seed, p, cat):
    # Reciprocal coverage of a surface in global coordinates. Never reuse
    # the previous frame's points as current measurements.
    ped = cat.startswith("human")
    dist = 0.21 if ped else 0.36
    q = local_xyz(p, b)
    margin = np.array([0.16, 0.14, 0.14]) if ped else np.array([0.30, 0.20, 0.18])
    take = (abs(q) <= half(b) + margin).all(1) & (q[:, 2] >= -half(b)[2] - 0.08)
    pts = p[take]
    if len(pts) < 6 or len(seed) < 6:
        return None, 0
    f = cKDTree(seed).query(pts)[0] < dist
    v = pts[f]
    if len(v) < 6:
        return None, 0
    ratio = (cKDTree(v).query(seed)[0] < dist).mean()
    if ratio < 0.45 or len(v) < len(seed) * 0.30:
        return None, 0
    return enclosing(v, b), float(ratio)


def guide(b, cat, start, end, clock, cloud):
    p0 = cloud(start, b)
    seed = p0[support(b, p0)]
    if len(seed) < 6:
        return start, "Redraw first anchor", []
    trace = []
    last = b
    oldbox = None
    cap = min(end, start + 16)
    for i in range(start + 1, cap + 1):
        p = cloud(i, last)
        dt = clock(i) - clock(i - 1)
        fixed, ratio = (
            persistent(b, seed, p, cat) if delta(last, b)[0] < 1.3 else (None, 0)
        )
        if oldbox is None:
            x, why = refine(last, p, cat)
        else:
            x, why = advance(oldbox, last, clock(i - 1) - clock(i - 2), dt, cat, p)
        n = int(support(x, p).sum()) if why == "scan" else 0
        # A large common patch supports a nearly stationary object even
        # when a standard cluster falls below its minimum count.
        static = fixed is not None and (
            n < 10
            or (len(seed) < 24 and (n > 2 * len(seed) or delta(x, fixed)[0] > 0.48))
        )
        if static:
            x = fixed
            n = int(support(x, p).sum())
        d, turn = delta(last, x)
        drift, heading = delta(b, x)
        shape = np.max(abs(np.log(np.maximum(x[1], 0.001) / last[1])))
        err = (
            0
            if oldbox is None
            else np.linalg.norm(
                np.subtract(x[0], last[0])
                - np.subtract(last[0], oldbox[0]) * dt / (clock(i - 1) - clock(i - 2))
            )
        )
        reject = ""
        stop = ""
        if not static and len(seed) < 12 and (d > 0.85 or n > len(seed) * 3):
            reject = "Verify sparse cluster"
        elif not static and len(seed) < 32 and d > 1.25 and shape > 0.4:
            reject = "Abrupt cluster change"
        elif n < max(6 if static else 10, 0.2 * len(seed)):
            reject = "Too few points in the same cluster"
        elif (
            turn > 22
            or (not static and (err > 1.55 or shape > 0.70))
            or (oldbox is None and d > max(4, min(12 * dt, 0.5 * b[1][1])))
        ):
            reject = "Uncertain association"
        elif heading > 12 or turn > 8:
            stop = "Heading change"
        elif not static and err > 0.70:
            stop = "Speed or visibility change"
        elif not static and (n < 0.46 * len(seed) or shape > 0.33):
            stop = "Visible surface changed"
        elif len(seed) < 24 and i - start >= 3 and (ratio < 0.65 or shape > 0.30):
            stop = "Check sparse cluster"
        elif drift > 8:
            stop = "Displacement exceeds 8 m"
        elif static and i - start >= 2 and (ratio < 0.60 or shape > 0.5):
            stop = "Less shared surface"
        trace.append(
            dict(
                i=i,
                n=n,
                box=x if not reject else None,
                reason=reject or stop,
                ratio=ratio,
                static=static,
            )
        )
        if reject:
            return i - 1, reject, trace
        if stop:
            return i, stop, trace
        oldbox, last = last, x
    return cap, "End of scan range", trace


def between(b, p, cat, left, right):
    """Compare free cluster fit with an anchor-constrained current-scan fit."""
    x, status = refine(b, p, cat)
    m = support(b, p)
    d, turn = delta(left, right)
    # Avoid clipping a strongly moving or rotating target to a straight chord.
    if turn > 8 or d > 3.5:
        return x, status
    small = cat.startswith("human")
    q = local_xyz(p, b)
    lo, hi = -half(b), half(b)
    pad = np.array([0.14, 0.12, 0.12]) if small else np.array([0.26, 0.16, 0.18])
    # Use union of both footprints when changes in visible support dominate.
    if d < 2.3 and turn < 5:
        offset = np.array(
            [rot(b[2]).T.dot(np.subtract(t[0], b[0])) for t in [left, right]]
        )
        extent = np.array([half(left), half(right)])
        lo = np.minimum(lo, (offset - extent).min(0))
        hi = np.maximum(hi, (offset + extent).max(0))
    take = ((q >= lo - pad) & (q <= hi + pad)).all(1) & (q[:, 2] > lo[2] - 0.06)
    v = p[take]
    fit = enclosing(v, b)
    if fit is None:
        return x, status
    # Avoid fitting distant clutter. Preserve a well-supported free fit.
    if status == "scan":
        z = support(x, p)
        shared = (z & take).sum()
        if z.sum() >= 18 and delta(x, b)[0] < 1.25 and delta(x, b)[1] < 6:
            return x, status
        if shared >= 0.90 * max(z.sum(), len(v)) and delta(x, b)[1] < 4:
            return x, status
        if len(v) > 65 and shared >= 0.7 * len(v) and delta(x, b)[0] < 0.5:
            return x, status
    if len(v) < max(6, 0.75 * m.sum()) or delta(fit, b)[0] > 1.1:
        return x, status
    return fit, "scan"
