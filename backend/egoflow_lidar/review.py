"""Rank review positions between two confirmed keyframes, never auto-confirm."""

import numpy as np
from .v7 import delta, support, gaps, surface


def review(l, r, boxes, cloud):
    ranked = []
    for i in range(l + 1, r):
        x = boxes.get(i)
        if x is None:
            continue
        p = cloud(i, x)
        mask = support(x, p)
        if mask.sum() < 12:
            continue
        d = surface(p, x)
        if d is not None and (d[mask] > 0).sum() < 10:
            continue
        z = float((d[mask] <= 0).mean()) if d is not None else 0.0
        a, c = boxes.get(i - 1), boxes.get(i + 1)
        if a and c:
            jump = np.linalg.norm(np.add(a[0], c[0]) - 2 * np.array(x[0]))
            angle = delta(x, a)[1] + delta(x, c)[1] - delta(a, c)[1]
            risk = min(1.0, jump) + min(1.0, angle / 12)
        else:
            risk = 1.25
        risk += min(1.0, z * 6) + min(0.8, max(gaps(x, p)) * 3)
        ranked.append((risk * (0.6 + min(i - l, r - i) / (r - l)), i))
    return max(ranked)[1] if ranked and max(ranked)[0] >= 0.55 else None
