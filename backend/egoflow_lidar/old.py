"""Only a drawn box, class, clock and current or recorded XYZ. No reference reader."""

from .assistant3d import rot

from .motion import refine, advance, turn, yaw, R
import numpy as np
import math


def delta(x, y):
    return float(np.linalg.norm(np.subtract(x[0], y[0]))), abs(
        math.degrees(turn(yaw(x[2]) - yaw(y[2])))
    )


def support(b, p):
    h = np.array(b[1])[[1, 0, 2]] / 2
    q = np.abs(np.einsum("ni,ij->nj", p - b[0], rot(b[2])))
    return (q <= h + 1e-6).all(1)


def suggest(b, p, cat):
    fit, why = refine(b, p, cat)
    if why != "scan":
        return b, "No point cluster"
    d, a = delta(fit, b)
    m, n = support(b, p), support(fit, p)
    share = (m & n).sum() / max(1, n.sum())
    if n.sum() < 15 or share < 0.48:
        return b, "Too few shared points"
    if (
        d > min(0.65, 0.55 * min(b[1][:2]))
        or a > 13
        or max(abs(np.log(np.maximum(fit[1], 0.001) / b[1]))) > 0.45
    ):
        return b, "Excessive shift or shape change"
    if d < 0.045 and a < 1.5 and np.linalg.norm(np.subtract(fit[1], b[1])) < 0.08:
        return b, "Keep anchor"
    return fit, "Preview fit"


def guide(b, cat, start, end, clock, cloud):
    last = b
    trace = []
    origin = support(b, cloud(start, b)).sum()
    if origin < 12:
        return start, "Check first anchor", trace
    for i in range(start + 1, min(start + 16, end) + 1):
        p = cloud(i, last)
        dt = clock(i) - clock(i - 1)
        if i == start + 1:
            x, status = refine(last, p, cat)
        else:
            x, status = advance(old, last, clock(i - 1) - clock(i - 2), dt, cat, p)
        n = int(support(x, p).sum()) if status == "scan" else 0
        dist, ang = delta(last, x)
        drift, heading = delta(b, x)
        shape = float(np.max(abs(np.log(np.maximum(x[1], 0.001) / last[1]))))
        err = (
            0
            if i == start + 1
            else np.linalg.norm(
                np.subtract(x[0], last[0])
                - np.subtract(last[0], old[0]) * dt / (clock(i - 1) - clock(i - 2))
            )
        )
        stop = ""
        if n < max(12, origin * 0.20):
            stop = "Lost LiDAR support"
        elif shape > 0.64 or ang > 22 or err > 1.55:
            stop = "Abrupt cluster change"
        elif heading > 12 or ang > 8:
            stop = "Heading change"
        elif err > 0.70:
            stop = "Speed or visibility change"
        elif n < origin * 0.46 or shape > 0.33:
            stop = "Visible surface changed"
        elif drift > 8:
            stop = "Displacement exceeds 8 m"
        trace.append(dict(i=i, n=n, box=x if n else None, reason=stop))
        if stop:
            if stop in ["Lost LiDAR support", "Abrupt cluster change"]:
                return i - 1, stop, trace
            return i, stop, trace
        old, last = last, x
    return min(start + 16, end), "End of scan range", trace
