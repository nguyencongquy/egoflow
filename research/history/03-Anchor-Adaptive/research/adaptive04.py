"""Independent two-anchor offline LiDAR experiment. No reference data interface."""
from dataclasses import dataclass
from itertools import product
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


@dataclass(frozen=True)
class State:
    x: float
    y: float
    yaw: float
    cost: float
    support: int = 0
    faces: int = 0

    @property
    def xy(self):
        return np.array([self.x, self.y])


def wrap(x):
    return (x + np.pi) % (2 * np.pi) - np.pi


@lru_cache(maxsize=48)
def scan(path, calib_t, calib_q, ego_t, ego_q):
    if not Path(path).is_file():
        return None
    points = np.fromfile(path, dtype="<f4").reshape(-1, 5)[:, :3]
    rotation, ego = Rotation.from_quat([calib_q, ego_q], scalar_first=True)
    return (ego * rotation).apply(points[np.isfinite(points).all(axis=1)]) + ego.apply(calib_t) + ego_t


def read_scan(root, frame):
    c, e = frame["calib"], frame["ego"]
    return scan(str(Path(root) / frame["path"]), tuple(c["translation"]), tuple(c["rotation"]),
                tuple(e["translation"]), tuple(e["rotation"]))


def local(xy, yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    return xy @ np.array([[c, -s], [s, c]])


def groups(points):
    cells = {}
    for i, cell in enumerate(np.floor(points / 0.55).astype(int)):
        cells.setdefault(tuple(cell), []).append(i)
    neighbors = tuple(x for x in product((-1, 0, 1), repeat=2) if x != (0, 0))
    while cells:
        start, indices = cells.popitem()
        stack = [start]
        while stack:
            x, y = stack.pop()
            for dx, dy in neighbors:
                position = x + dx, y + dy
                if position in cells:
                    indices.extend(cells.pop(position))
                    stack.append(position)
        if len(indices) >= 8:
            yield points[indices]


def face_offset(points, center, dim, yaw, origin):
    if points is None:
        return []
    half = np.array(dim)[[1, 0]] / 2
    p = points - center
    crop = ((abs(p[:, 0]) < max(dim) + 0.4) & (abs(p[:, 1]) < max(dim) + 0.4)
            & (p[:, 2] > -dim[2] / 2 + 0.25) & (p[:, 2] < dim[2] / 2 + 0.15))
    xy = local(p[crop, :2], yaw)
    xy = xy[(abs(xy) <= half + 0.12).all(axis=1)]
    if len(xy) < 12:
        return []
    side = np.sign(local(np.asarray(origin[:2]) - center[:2], yaw))
    residual = half - xy * side
    return [float(np.median(residual[(residual[:, a] >= -0.12) & (residual[:, a] <= 0.24), a]))
            for a in (0, 1) if sum((residual[:, a] >= -0.12) & (residual[:, a] <= 0.24)) >= 6]


def fit_component(cluster, center, half, yaw, origin, offset):
    seed = (np.quantile(cluster, 0.10, axis=0) + np.quantile(cluster, 0.90, axis=0)) / 2
    angles = yaw + np.deg2rad(np.arange(-42, 43))
    c, s = np.cos(angles), np.sin(angles)
    bases = np.stack((np.stack((c, -s), axis=-1), np.stack((s, c), axis=-1)), axis=-2)
    hits = (cluster - seed) @ bases
    lo, hi = np.quantile(hits, (0.10, 0.90), axis=1)
    span = hi - lo
    side = np.sign((np.asarray(origin[:2]) - seed) @ bases)
    expected = np.where(side > 0, hi, lo) - side * (half - offset)
    prior = (center[:2] - seed) @ bases
    low = hi - half - 0.10
    high = lo + half + 0.10
    prior = np.clip(prior, np.minimum(low, high), np.maximum(low, high))
    # A single visible face constrains its normal. Shrink the weak tangent toward the prior.
    long_face = span[:, 0] > 0.55 * (2 * half[0])
    short_face = span[:, 1] > 0.50 * (2 * half[1])
    observable = np.column_stack((short_face, long_face))
    fitted = np.where(observable, expected, 0.75 * prior + 0.25 * expected)
    q = hits - fitted[:, None, :]
    outline = np.min(abs(q - side[:, None, :] * (half - offset)), axis=2)
    excess = np.maximum(abs(q) - half - 0.12, 0).sum(axis=2)
    costs = (np.mean(np.minimum(outline, 1.2), axis=1) * 3
             + np.mean(np.minimum(excess, 2), axis=1) * 6
             + abs(angles - yaw) * 0.35 + np.maximum(span - 2 * half, 0).sum(axis=1) * 0.7
             + 0.5 * (2 - observable.sum(axis=1)))
    # A one-face patch cannot establish a new heading.
    costs[(observable.sum(axis=1) < 2) & (np.arange(len(angles)) != 42)] = np.inf
    i = int(np.argmin(costs))
    pos = fitted[i] @ bases[i].T + seed
    return State(*pos, float(angles[i]), float(costs[i]), len(cluster), int(observable[i].sum()))


def candidates(points, center, dim, yaw, origin, offset):
    base = State(*center[:2], yaw, 2.4)
    if points is None:
        return [base]
    p = points - center
    crop = (abs(p[:, 0]) <= 13) & (abs(p[:, 1]) <= 13) & (p[:, 2] > -dim[2] / 2 + 0.25) & (p[:, 2] < dim[2] / 2 + 0.20)
    xy = points[crop, :2]
    xy = xy[np.linalg.norm(xy - center[:2], axis=1) <= 13]
    components = []
    half = np.array(dim)[[1, 0]] / 2
    for cluster in groups(xy):
        if len(cluster) > 1700 or np.linalg.norm(np.ptp(cluster, axis=0)) > 1.55 * np.linalg.norm(half * 2):
            continue
        if len(cluster) > 300:
            cluster = cluster[np.linspace(0, len(cluster)-1, 300, dtype=int)]
        components.append(cluster)
    components.sort(key=lambda p: (np.linalg.norm(p.mean(axis=0) - center[:2]) * 0.12 - min(len(p), 60) * 0.016,
                                   *p.mean(axis=0)))
    out = [fit_component(g, center, half, yaw, origin, offset) for g in components[:8]]
    out = [st for st in out if abs(wrap(st.yaw-yaw)) <= np.deg2rad(40)]
    fit = []
    for i, st in enumerate(out):
        others = [np.linalg.norm(st.xy - x.xy) for j, x in enumerate(out) if j != i]
        competing = 0.25 if any(0.5 < d < 1.5 * half[1] for d in others) else 0
        cost = st.cost + 0.10 * np.linalg.norm(st.xy - center[:2]) + 5 / (8 + st.support) + competing
        fit.append(State(st.x, st.y, st.yaw, cost, st.support, st.faces))
    fit.sort(key=lambda s: (s.cost, s.x, s.y))
    return [base, *fit[:5]]


def pair_paths(layers, time):
    """Exact top two distinct sequences for the discretized second-order costs."""
    best = {(0, 0): [(0.0, (0,))]}
    positions = [np.array([[s.x, s.y] for s in layer]) for layer in layers]
    headings = [np.array([s.yaw for s in layer]) for layer in layers]
    velocity = []
    for k in range(1, len(layers)):
        dt = abs(time[k] - time[k-1])
        v = (positions[k][None, :, :] - positions[k-1][:, None, :]) / dt
        velocity.append(v)
        speed = np.linalg.norm(v, axis=-1)
        yaw_rate = abs(wrap(headings[k][None, :] - headings[k-1][:, None])) / dt
        link = dt * (0.025 * speed + 0.12 * np.maximum(speed - 16, 0) ** 2 + 0.18 * yaw_rate)
        if k > 1:
            avg_dt = abs(time[k] - time[k-2]) / 2
            dv = np.linalg.norm(v[None, :, :, :] - velocity[-2][:, :, None, :], axis=-1)
            acceleration = 0.22 * dv ** 2 / avg_dt
        updated = {}
        for j in range(len(layers[k-1])):
            for h, current in enumerate(layers[k]):
                options = []
                for p in range(len(layers[k-2]) if k > 1 else 1):
                    penalty = acceleration[p, j, h] if k > 1 else 0
                    options.extend((score + current.cost + link[j, h] + penalty, seq + (h,))
                                   for score, seq in best.get((p, j), ()))
                updated[j, h] = sorted(options)[:2]
        best = updated
    return sorted(item for options in best.values() for item in options)[:2]


def smooth(values, weights, t, strength):
    n = len(t)
    d = np.zeros((n-2, n))
    dt = np.diff(t)
    for i in range(n-2):
        a, b = 1 / dt[i], 1 / dt[i+1]
        d[i, i:i+3] = [a, -a-b, b]
    system = np.diag(weights) + strength * d.T @ d
    rhs = (np.asarray(weights) * values)[1:-1] - system[1:-1, :][:, [0, -1]] @ values[[0, -1]]
    return np.r_[values[0], np.linalg.solve(system[1:-1, 1:-1], rhs), values[-1]]


def road_adjust(points, center, dim, yaw):
    if points is None:
        return 0., 0
    diff = points - center
    half = np.array(dim)[[1, 0]] / 2
    near = (abs(diff[:, 0]) <= max(dim)) & (abs(diff[:, 1]) <= max(dim))
    p = diff[near]
    xy = local(p[:, :2], yaw)
    foot = (abs(xy) <= half + 0.45).all(axis=1) & (abs(xy) >= half).any(axis=1)
    bottom = dim[2] / 2
    ground = foot & (abs(p[:, 2] + bottom) <= 0.30)
    quadrants = np.sign(xy[ground])
    z = p[ground, 2] + bottom
    if len(z) < 20:
        return 0., len(z)
    sites = [z[(quadrants == q).all(axis=1)] for q in product((-1, 1), repeat=2)]
    if any(len(x) < 4 for x in sites):
        return 0., len(z)
    elevations = [np.median(x) for x in sites]
    if np.ptp(elevations) > 0.08 or np.ptp(np.quantile(z, [0.1, 0.9])) > 0.13:
        return 0., len(z)
    return float(np.clip(np.median(elevations), -0.10, 0.10)), len(z)


def solve(frames, prior, root, category, use_road=False):
    """Return proposals and diagnostics. The caller applies the chosen score-blind gates."""
    time = np.array([f["lidar_ts"] for f in frames], dtype=float) / 1e6
    time -= time[0]
    if np.any(np.diff(time) <= 0):
        raise ValueError("LiDAR clock must increase")
    xyz = np.array([p[0] for p in prior])
    dims = np.array([p[1] for p in prior])
    q = np.array([p[2] for p in prior])
    yaw = np.unwrap(np.arctan2(2*(q[:,0]*q[:,3]+q[:,1]*q[:,2]), 1-2*(q[:,2]**2+q[:,3]**2)))
    static = np.linalg.norm(xyz[-1, :2]-xyz[0, :2]) <= 0.30 and abs(wrap(yaw[-1]-yaw[0])) <= np.deg2rad(5)
    if static or category != "vehicle.car" or len(prior) > 19:
        return {}, {"reason": "static_preserved" if static else "class_or_span_ineligible"}
    start, end = [State(*xyz[i, :2], yaw[i], 0) for i in (0, -1)]
    scans = [read_scan(root, f) for f in frames]
    origins = [f["ego"]["translation"] for f in frames]
    offsets = []
    for i in (0, -1):
        offsets.extend(face_offset(scans[i], xyz[i], dims[i], yaw[i], origins[i]))
    offset = float(np.clip(np.median(offsets), 0.015, 0.16)) if offsets else 0.08
    size = np.median(dims[[0,-1]], axis=0)
    layers = [[start]] + [candidates(scans[i], xyz[i], size, yaw[i], origins[i], offset)
                          for i in range(1, len(prior)-1)] + [[end]]
    paths = pair_paths(layers, time)
    reverse = pair_paths(layers[::-1], time[::-1])
    choice = paths[0][1]
    margin = paths[1][0] - paths[0][0] if len(paths) > 1 else None
    supported = sum(i != 0 for i in choice[1:-1])
    agreement = list(choice) == list(reversed(reverse[0][1]))
    reason = "proposal" if (agreement and margin is not None and margin >= 0.12 and supported >= 0.6*(len(prior)-2)) else "ambiguous_or_sparse"
    out = {"multi": {}, "single": {}, "multi_road": {}}
    selected = [layers[i][h] for i, h in enumerate(choice)]
    single = [min(layer, key=lambda s: (s.cost, np.linalg.norm(s.xy-xyz[i,:2])))
              for i, layer in enumerate(layers)]
    weights = np.array([1.0 if s.support else 0.25 for s in selected])
    x = smooth(np.array([s.x for s in selected]), weights, time, 0.25)
    y = smooth(np.array([s.y for s in selected]), weights, time, 0.25)
    angles = smooth(np.unwrap([s.yaw for s in selected]), weights, time, 0.75)
    for i in range(1, len(prior)-1):
        for method, st in (("multi", selected[i]), ("single", single[i])):
            chosen = st.support >= 8 and st.cost < layers[i][0].cost
            if method == "multi":
                chosen = chosen and reason == "proposal"
            if not chosen:
                continue
            px, py, angle = (x[i], y[i], angles[i]) if method == "multi" else (st.x, st.y, st.yaw)
            if abs(wrap(angle - yaw[i])) > np.deg2rad(40):
                continue
            if np.hypot(px-xyz[i,0], py-xyz[i,1]) < 0.08 and abs(wrap(angle-yaw[i])) < np.deg2rad(1):
                continue
            rot = (float(np.cos(angle/2)), 0., 0., float(np.sin(angle/2)))
            box = [(float(px), float(py), float(xyz[i,2])), tuple(size), rot]
            out[method][i] = box
            if use_road and method == "multi":
                delta, support = road_adjust(scans[i], np.asarray(box[0]), size, angle)
                out["multi_road"][i] = [(box[0][0], box[0][1], box[0][2]+delta), box[1], box[2]]
    return out, {"reason": reason, "margin": margin, "forward_cost": paths[0][0], "reverse_cost": reverse[0][0],
                 "direction_agreement": agreement, "support": supported, "offset": offset, "path": choice,
                 "alternate": paths[1][1] if len(paths) > 1 else None,
                 "candidates": [[vars(st) for st in layer] for layer in layers],
                 "scan_missing": sum(p is None for p in scans)}
