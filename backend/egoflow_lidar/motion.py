"""Global-frame cuboid experiments. Inputs are anchor geometries, timestamps and optional current XYZ only."""

import numpy as np, math
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from n1_02b.contract import yaw_from_quat as yaw, quat_from_yaw, quat_mul


def R(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def turn(a):
    return math.remainder(a, 2 * math.pi)


def mul(a, b):
    return np.einsum("ij,jk->ik", a, b)


def forecast(a, b, dt, t, cat):
    if a is None:
        return b
    v = np.subtract(b[0], a[0]) / dt
    speed = math.hypot(*v[:2])
    w = turn(yaw(b[2]) - yaw(a[2])) / dt
    ped = cat.startswith("human")
    # A receding visible face shifts the support center by half the size loss.
    if not ped and 1.6 < speed < 4 and t <= 0.55 and abs(w) < 0.035:
        return (
            (b[0][0] + v[0] * t, b[0][1] + v[1] * t, b[0][2]),
            tuple(b[1]),
            tuple(b[2]),
        )
    if not ped:
        ratio = np.linalg.norm(np.subtract(b[1][:2], a[1][:2])) / (0.1 + 2 * speed * dt)
        if speed < 0.18 and dt > 1.4 and t <= dt and abs(w) < 0.03:
            return (
                tuple(b[0] + v * t),
                tuple(b[1]),
                tuple(quat_mul(quat_from_yaw(w * t), b[2])),
            )
        if speed < 0.18 or (speed < 1.5 and ratio > 0.72):
            return b
        # Regularize motion normal to the vehicle axis when side support changes.
        u = R(yaw(b[2]) - 0.5 * w * dt)
        lv = u.T.dot(v)
        if lv[0] > 0 and abs(lv[1]) < 0.6 * lv[0]:
            lv[1] *= 0.25
        v = u.dot(lv)
        w = np.clip(w, -0.48, 0.48) * min(1, speed / 0.85)
    v[2] = np.clip(v[2], -0.09 * speed, 0.09 * speed) if speed > 4 else 0
    # Damped yaw-rate and velocity integration.
    tau = 1.3 if ped else (1.15 if speed < 3.5 else 3.5)
    if speed > 1.6 and abs(w) > 0.07 and not ped:
        tau = 4.0
    distance = t if ped else tau * (-math.expm1(-t / tau))
    theta = w * (-math.expm1(-t)) if speed < 1.6 else w * min(t, 1.75)
    delta = R(0.5 * theta).dot(v) * distance
    return tuple(b[0] + delta), tuple(b[1]), tuple(quat_mul(quat_from_yaw(theta), b[2]))


def ground(p, ceiling):
    v = p[(p[:, 2] > -1.6) & (p[:, 2] < ceiling + 0.25)]
    if len(v) < 15:
        return None
    if len(v) > 1200:
        v = v[:: math.ceil(len(v) / 1200)]
    x = np.c_[v[:, :2], np.ones(len(v))]
    y = v[:, 2]
    ids = np.random.default_rng(718).integers(len(v), size=(128, 3))
    ids = ids[abs(np.linalg.det(x[ids])) > 1.0]
    u = np.linalg.solve(x[ids], y[ids][..., None])[:, :, 0]
    u = u[(np.linalg.norm(u[:, :2], axis=1) < 0.12) & (u[:, 2] < ceiling)]
    if not len(u):
        return None
    a = u[np.argmax((abs(mul(x, u.T) - y[:, None]) < 0.055).sum(0))]
    for _ in range(3):
        m = abs(np.einsum("ij,j->i", x, a) - y) < 0.07
        if m.sum() < 12:
            return None
        a = np.linalg.lstsq(x[m], y[m], rcond=None)[0]
    return a


def side(r, limit):
    # Voting in the horizontal plane. Long, populated lines dominate single scans of road edges.
    r = r[(r[:, 2] > 0.27) & (r[:, 2] < 2.15)]
    if len(r) < 12:
        return 0.0
    angles = np.radians(np.arange(-limit, limit + 0.5, 0.5))
    x, y = r[:, :2].T
    a = np.cos(angles[:, None])
    b = np.sin(angles[:, None])
    X = x * a + y * b
    Y = y * a - x * b
    best = 0.0
    angle = 0.0
    for sign in [-1, 1]:
        v = sign * Y
        h = np.quantile(v, 0.96, axis=1)
        mask = abs(v - h[:, None]) < 0.075
        span = np.where(mask, X, -99).max(1) - np.where(mask, X, 99).min(1)
        score = np.minimum(span, 5) * np.sqrt(mask.sum(1) / len(x)) - abs(angles) * 1.6
        score[(mask.sum(1) < 7) | (span < 1.65)] = 0
        j = np.argmax(score)
        if score[j] > best:
            best = score[j]
            angle = angles[j]
    return float(angle) if best > 0.86 else 0.0


def refine(prior, points, cat, radius=4.5):
    c = np.array(prior[0])
    a = yaw(prior[2])
    M = R(a)
    w, l, h = prior[1]
    ped = cat.startswith("human")
    bus = "bus" in cat
    truck = "truck" in cat
    p = mul(points - c, M)
    p[:, 2] += c[2]
    p = p[(abs(p[:, 0]) < l / 2 + radius + 2) & (abs(p[:, 1]) < w / 2 + radius + 2)]
    u = ground(p, c[2] - 0.28 * h)
    if u is None:
        if len(p) < 15:
            return prior, "plane"
        u = [0, 0, np.quantile(p[:, 2], 0.08)]
    z = p[:, 2] - p[:, 0] * u[0] - p[:, 1] * u[1] - u[2]
    L, W, H = (
        (1.1, 1.2, 2.3)
        if ped
        else ((13, 3.5, 4.1) if bus else ((7, 3, 3.7) if truck else (5.6, 2.7, 2.35)))
    )
    clearance = (
        0.225
        if np.linalg.norm(u[:2]) > 0.05 and not ped and h < 1.3
        else (0.13 if bus else 0.107)
    )
    ok = (
        (z > clearance)
        & (z < H)
        & (abs(p[:, 0]) < max(l, L * 0.72) / 2 + radius)
        & (abs(p[:, 1]) < max(w, W * 0.7) / 2 + min(radius, 2.2))
    )
    p = p[ok]
    z = z[ok]
    if len(p) < 10:
        return prior, "sparse"
    # Compress XY cells before building the neighborhood graph.
    _, idx, inverse = np.unique(
        np.floor(p[:, :2] / 0.09).astype(int),
        axis=0,
        return_index=True,
        return_inverse=True,
    )
    tree = cKDTree(p[idx, :2])
    graph = tree.sparse_distance_matrix(
        tree, 0.28 if ped else 0.67, output_type="coo_matrix"
    )
    n, lab = connected_components(graph, directed=False)
    lab = lab[inverse]
    best = None
    for j in range(n):
        m = lab == j
        if m.sum() < 10:
            continue
        r = p[m]
        size = np.ptp(r, axis=0)
        center = (r.max(0) + r.min(0)) / 2
        if size[0] > L + 0.6 or size[1] > W + 1.4 or size[2] < 0.27:
            continue
        error = (
            math.hypot(center[0], 1.6 * center[1])
            + 0.35 * np.linalg.norm(size - [l, w, h])
            - 0.48 * math.log(len(r))
        )
        if best is None or error < best[0]:
            best = error, m
    if best is None:
        return prior, "cluster"
    m = best[1]
    r = p[m]
    mid = (r.min(0) + r.max(0)) / 2
    if bus:
        # Align the long side before excluding gaps between strips.
        tube = (abs(p[:, 1]) < w / 2 + 0.42) & (abs(p[:, 0]) < l / 2 + 0.72)
        if tube.sum() >= 50 and np.ptp(p[tube, 0]) > 0.8 * l:
            m = tube
            r = p[m]
            mid = (r.min(0) + r.max(0)) / 2
    if not ped and not truck and not bus:
        # Merge scan stripes separated on the roof or the far face.
        dist = 0.95 if not bus else 1.65
        for _ in range(4):
            cur = p[m]
            near = cKDTree(cur).query(p)[0] < dist
            take = np.isin(lab, np.unique(lab[near]))
            lim = np.maximum([l, w], [4.75, 2.28]) if not bus else [12.65, 3.12]
            if np.all(np.ptp(p[take, :2], axis=0) <= np.array(lim) + [0.32, 0.5]):
                m = take
            else:
                break
        r = p[m]
        mid = (r.min(0) + r.max(0)) / 2
    if math.hypot(mid[0], mid[1]) > radius:
        return prior, "distance"
    # Re-include disconnected returns along the same surface.
    ext = np.maximum([l, w], [np.ptp(r[:, 0]), np.ptp(r[:, 1])])
    ext = np.minimum([L, W], ext + [0.45, 0.32])
    if not ped and not bus:
        close = (abs(p[:, :2] - mid[:2]) < ext / 2).all(1)
        m |= close & (cKDTree(r).query(p)[0] < 1.35)
    if not ped and not truck and not bus and len(r) > 80:
        # A long rigid target can have isolated returns on its opposite end.
        lower = r.min(0)
        upper = r.max(0)
        span = upper - lower
        bounds = np.maximum([l, w], [4.55, 2.1]) if not bus else np.array([12.1, 2.9])
        margin = np.maximum([0.16, 0.12], bounds - span[:2] + 0.09)
        m |= ((p[:, :2] > lower[:2] - margin) & (p[:, :2] < upper[:2] + margin)).all(
            1
        ) & (cKDTree(r).query(p)[0] < 2.0)
    r = p[m]
    if not ped and not bus and len(r) >= 20:
        # Fragmented roof strips. Require other returns close to each recovered group.
        dev = side(r, 18)
        local = mul(r, R(dev))
        mid2 = (local.min(0) + local.max(0)) / 2
        d = abs(mul(p, R(dev)) - mid2)
        reach = np.maximum(np.ptp(local, axis=0)[:2], [min(l, 4.8), min(w, 1.85)])
        space = np.maximum(0.5 * reach + 0.1, reach - 0.5 * np.ptp(local, axis=0)[:2])
        space[1] = max(space[1], 1.9 - 0.5 * np.ptp(local[:, 1]))
        candidates = (d[:, :2] < space).all(1) & (z > 0.22) & (d[:, 2] < 1.45)
        if candidates.sum() > 1:
            v = p[candidates]
            support = cKDTree(v).query(v, k=2)[0][:, 1] < 0.36
            add = np.where(candidates)[0][support]
            if len(add) and np.ptp(np.vstack([r, p[add]]), axis=0)[1] < W + 0.35:
                m[add] = True
        r = p[m]
    if len(r) > 12:
        idx = np.where(m)[0]
        nn = cKDTree(r).query(r, k=2)[0][:, 1]
        for axis in [0, 1]:
            order = np.argsort(r[:, axis])
            for i, j in [(0, 1), (-1, -2)]:
                if (
                    abs(r[order[i], axis] - r[order[j], axis]) > 0.5
                    and nn[order[i]] > 0.65
                ):
                    m[idx[order[i]]] = False
    r = p[m]
    test = r.copy()
    test[:, 2] = z[m]
    da = 0 if ped else side(test, 18)
    if len(r) > 100 and not bus and not truck:
        front = r[
            (r[:, 0] > np.max(r[:, 0]) - 0.38)
            & (abs(r[:, 1] - np.median(r[:, 1])) < 0.72)
            & (z[m] < 1)
        ]
        if len(front) > len(r) * 0.18 and np.ptp(front[:, 1]) > 0.9:
            dy = front[:, 1] - front[:, 1].mean()
            da = (
                np.clip(
                    -np.arctan(np.dot(dy, front[:, 0]) / np.dot(dy, dy)), -0.12, 0.12
                )
                * 0.6
            )
    x = mul(r, R(da))
    lo = x.min(0) - 0.008
    hi = x.max(0) + 0.008
    size = hi - lo
    # Reject lower returns just inside the fitted volume if compatible with ground.
    raw = mul(mul(points - c, M), R(da))
    raw[:, 2] += c[2]
    inner = raw[((raw >= lo) & (raw <= hi)).all(1)]
    if len(inner) > len(r):
        v = mul(inner, R(-da))
        low = inner[v[:, 2] - v[:, 0] * u[0] - v[:, 1] * u[1] - u[2] < 0.09]
        if len(low) and low[:, 2].max() < np.quantile(x[:, 2], 0.2):
            valid = x[:, 2] > low[:, 2].max() + 0.005
            if valid.sum() > 0.9 * len(x):
                lo = x[valid].min(0) - 0.004
                hi = x[valid].max(0) + 0.004
                size = hi - lo
    if min(size) < 0.25 or (size > [L, W, H]).any():
        if ped or l > 2.7:
            return prior, "extent"
        # Partial cuboids. Restrict the search before attaching a nearby occluder.
        sel = (
            (abs(p[:, 0]) < l / 2 + 0.20)
            & (abs(p[:, 1]) < w / 2 + 0.14)
            & (abs(p[:, 2] - c[2]) < h / 2 + 0.12)
        )
        if sel.sum() < 10:
            return prior, "extent"
        x = p[sel]
        da = 0
        lo = x.min(0) - 0.006
        hi = x.max(0) + 0.006
        size = hi - lo
        if min(size) < 0.25:
            return prior, "extent"
    center = M.dot(R(da).dot((lo + hi) / 2))
    center[:2] += c[:2]
    return (
        tuple(center),
        tuple(size[[1, 0, 2]]),
        tuple(quat_mul(quat_from_yaw(da), prior[2])),
    ), "scan"


def history(previous, last, dt, t, cat, recent, step):
    """Optional last observed scan strictly between anchors, never target scan."""
    default = forecast(previous, last, dt, t, cat)
    if recent is None or step <= 0 or step >= dt or cat.startswith("human"):
        return default
    d = np.subtract(last[0], previous[0])
    v = d / dt
    s = np.linalg.norm(v[:2])
    z = np.subtract(last[0], recent[0]) / step
    diff = np.linalg.norm(z[:2] - v[:2])
    axis = R(yaw(last[2]))[:, 0]
    along = axis.dot(v)
    now = axis.dot(z)
    if (
        s < 0.22
        or along < 0.15
        or diff > 2.8
        or np.linalg.norm(np.subtract(last[1], recent[1])) > 0.85
    ):
        return default
    # Constant deceleration along heading. Stop at zero, never reverse.
    decel = 2 * (along - now) / (dt - step)
    omega = turn(yaw(last[2]) - yaw(previous[2])) / dt
    if decel > 0.12 and decel < 3 and now > -0.2:
        end = max(0, now - 0.5 * decel * step)
        horizon = min(t, end / decel)
        travel = end * horizon - 0.5 * decel * horizon**2
        theta = omega * horizon
    elif s > 1.3 and now > along and abs(omega) > 0.045:
        travel = min(now, along + 1.25) * t
        theta = np.clip(omega * t, -0.65, 0.65)
    else:
        return default
    a = R(theta * 0.5).dot(axis)
    return (
        tuple(last[0] + a * travel),
        tuple(last[1]),
        tuple(quat_mul(quat_from_yaw(theta), last[2])),
    )


def floor_guard(pred, last, cloud):
    """Lift only if the last scan supports a rising ground patch at the forecast."""
    c = np.array(pred[0])
    if np.linalg.norm(c[:2] - last[0][:2]) > 11:
        return pred
    p = cloud - c
    p[:, 2] = cloud[:, 2]
    p = p[(abs(p[:, 0]) < 6) & (abs(p[:, 1]) < 6)]
    u = ground(p, last[0][2] - 0.26 * last[1][2])
    if u is None:
        return pred
    m = abs(p[:, 2] - u[0] * p[:, 0] - u[1] * p[:, 1] - u[2]) < 0.06
    if (
        sum(m) < 40
        or min(np.sum(p[m, :2] > 0, axis=0)) < 6
        or min(np.sum(p[m, :2] < 0, axis=0)) < 6
    ):
        return pred
    slope = R(yaw(pred[2])).T.dot([u[0], u[1], 0])
    clearance = (
        u[2] + 0.09 + 0.5 * (abs(slope[0]) * pred[1][1] + abs(slope[1]) * pred[1][0])
    )
    delta = clearance - (c[2] - 0.5 * pred[1][2])
    if delta > 0.0:
        c[2] += min(delta, 0.35)
    return tuple(c), pred[1], pred[2]


def advance(old, last, dt, step, cat, cloud):
    """One causal tracking step. State consists only of the last two accepted inputs."""
    v = np.subtract(last[0], old[0]) / dt
    omega = turn(yaw(last[2]) - yaw(old[2])) / dt
    speed = np.linalg.norm(v[:2])
    if speed < 0.22:
        predicted = last
    else:
        angle = np.clip(omega * step, -0.32, 0.32)
        velocity = R(angle / 2).dot(v)
        velocity[2] = np.clip(velocity[2], -0.1 * speed, 0.1 * speed)
        predicted = (
            tuple(last[0] + velocity * step),
            last[1],
            tuple(quat_mul(quat_from_yaw(angle), last[2])),
        )
    return refine(predicted, cloud, cat)
