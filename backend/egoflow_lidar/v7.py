"""Runtime. Only sensor points, user geometry, category and relative time."""

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import connected_components
from . import v6
from .v6 import state
from .policy import support, local_xyz, half, rot, delta, gaps, enclosing
from .motion import ground


def surface(p, b):
    # Fit the road outside the footprint. Reject single-strip and curb-only estimates.
    q = local_xyz(p, b)
    h = half(b)
    ring = (abs(q[:, :2]) - h[:2]).max(1)
    v = p[(ring > 0.18) & (ring < 5.0)] - b[0]
    if len(v) < 40:
        return None
    v[:, 2] += b[0][2]
    plane = ground(v, b[0][2] - 0.28 * b[1][2])
    if plane is None or not np.isfinite(plane).all():
        return None
    err = abs(v[:, 2] - np.einsum("ij,j->i", v[:, :2], plane[:2]) - plane[2])
    patch = v[err < 0.08]
    if (
        len(patch) < 30
        or np.linalg.svd(patch[:, :2] - patch[:, :2].mean(0), compute_uv=False)[1] ** 2
        / len(patch)
        < 0.35
    ):
        return None
    tol = np.clip(0.055 + 2 * np.median(err[err < 0.08]), 0.065, 0.115)
    return (
        p[:, 2] - np.einsum("ij,j->i", p[:, :2] - b[0][:2], plane[:2]) - plane[2] - tol
    )


def refine(x, p, cat, anchors=(), hand=False, ablation="full"):
    # A human box supported on all faces wins even if the plane is uncertain.
    if x is None:
        return None
    ped = cat.startswith("human")
    q = local_xyz(p, x)
    h = half(x)
    inside = (abs(q) <= h + 1e-6).all(1)
    if inside.sum() < 6:
        return x
    g = np.r_[h - q[inside].max(0), h + q[inside].min(0)]
    if hand and g.max() <= 0.10:
        return x
    plane = surface(p, x)
    valid = (
        plane > 0
        if plane is not None and ablation != "cluster"
        else np.ones(len(p), bool)
    )
    m = inside & valid
    if m.sum() < 6 or m.sum() < 0.52 * inside.sum():
        return x
    cleaned = (enclosing(p[m], x) or x) if (m != inside).any() else x
    if delta(cleaned, x)[0] > 0.4:
        cleaned = x
    if ablation == "ground":
        return cleaned
    # Connect adjacent scan lines without bridging separated vehicles.
    pad = np.array([0.15, 0.12, 0.12]) if ped else np.array([0.32, 0.20, 0.18])
    if hand:
        pad *= 1.6
    take = (
        (abs(q) <= h + pad).all(1)
        & valid
        & (q[:, 2] >= -h[2] - (0.18 if hand else 0.06))
    )
    ids = np.flatnonzero(take)
    pts = q[ids]
    if len(pts) > 2200:
        return cleaned
    tree = cKDTree(pts / [1.0, 0.82, 1.35])
    pitch = np.median(tree.query(tree.data, k=2)[0][:, 1])
    radius = np.clip(2.8 * pitch, 0.22 if ped else 0.36, 0.38 if ped else 0.69)
    graph = tree.sparse_distance_matrix(tree, radius, output_type="coo_matrix")
    n, groups = connected_components(graph, directed=False)
    hits = np.bincount(groups[inside[ids]], minlength=n)
    main = hits.argmax()
    active = hits >= max(3, 0.16 * m.sum())
    active[main] = True
    if hits[main] < 0.4 * m.sum():
        return cleaned
    if n > 1 and hits[main] > 0.85 * m.sum():
        active[:] = False
        active[main] = True
    chosen = active[groups]
    # For auto boxes only modify membership with independent two-sided evidence.
    if not hand:
        if not anchors or ped or delta(*anchors)[0] > 2.2 or delta(*anchors)[1] > 5:
            return cleaned
        bounds = np.array([half(a) for a in anchors])
        offsets = np.array([rot(x[2]).T.dot(np.subtract(a[0], x[0])) for a in anchors])
        if abs(offsets).max() > 1.7:
            return cleaned
        lo = (offsets - bounds).min(0) - 0.12
        hi = (offsets + bounds).max(0) + 0.12
        overlap = ((pts >= lo) & (pts <= hi)).all(1)
        # Keep disconnected scan rings inside the envelope. Only prune
        # unsupported islands beyond both anchors.
        old = inside[ids]
        near = np.stack(
            [
                (np.abs(pts - off) <= extent + 0.035).all(1)
                for off, extent in zip(offsets, bounds)
            ]
        )
        add = chosen & near.all(0)
        chosen = (old & (chosen | overlap)) | add
        if not (chosen ^ old).any():
            return cleaned
    keep = ids[chosen]
    if len(keep) < 6 or inside[keep].sum() < 0.77 * m.sum():
        return cleaned
    if len(keep) == inside.sum() and inside[keep].all() and g.max() <= 0.08:
        return cleaned
    y = enclosing(p[keep], x)
    if not y or delta(x, y)[0] > (0.48 if hand else 0.38):
        return cleaned
    if hand and (
        delta(x, y)[0] > 0.42
        or np.any(np.array(y[1]) < 0.5 * np.array(x[1]))
        or len(keep) > 1.8 * m.sum()
    ):
        return cleaned
    # Recheck all returns inside the final projected prism.
    j = support(y, p)
    if (j & ~valid).sum() > (inside & ~valid).sum() or j.sum() > len(keep) * 1.08:
        return cleaned
    return y


def fit_anchor(b, p, cat):
    x, msg = v6.fit_anchor(b, p, cat)
    if max(gaps(b, p)) <= 0.10:
        return b, "Keep well-fitted anchor"
    if x is not b or support(b, p).sum() < 10:
        return x, msg
    y = refine(x, p, cat, hand=True)
    if y is x or delta(y, b)[0] > 0.5:
        return x, msg
    return y, "Preview fit"


def interval(b, p, a, c, cat, S, t):
    x, why = v6.interval(b, p, a, c, cat, S, t)
    if why != "scan":
        return x, why
    return refine(x, p, cat, (a, c)), why


def update(a, b, S, t, cat, p):
    x, why = v6.update(a, b, S, t, cat, p)
    return (refine(x, p, cat, ablation="ground"), why) if why == "scan" else (x, why)


def predict_unseen(a, b, S, h, cat):
    x = v6.predict_unseen(a, b, S, h, cat)
    if S.fixed or cat.startswith("human") or S.seconds <= 0:
        return x
    # Reduce apparent motion arising from a face entering or leaving view.
    change = np.linalg.norm(np.subtract(a[1][:2], b[1][:2]))
    travel = np.linalg.norm(np.subtract(a[0][:2], b[0][:2]))
    if change < 0.25 or travel > 2.5 or change < 0.85 * travel:
        return x
    weight = min(0.65, 0.35 * change / (travel + 0.1))
    return (tuple(np.array(x[0]) * (1 - weight) + np.array(b[0]) * weight), x[1], x[2])
