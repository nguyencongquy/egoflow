"""V5 preview. No access to reference data, IDs or scene lists."""

from .policy import support, delta, advance, refine, persistent
from . import policy as v4


def suggest(b, p, cat):
    x, reason = v4.suggest(b, p, cat)
    if reason != "Preview fit":
        return b, reason
    m, n = support(b, p), support(x, p)
    if (m & n).sum() < 0.6 * n.sum() or delta(x, b)[0] > 0.5:
        return b, "Reselect cluster and keep anchor"
    return x, reason


def between(b, p, cat, left, right):
    return v4.between(b, p, cat, left, right)


def guide(b, cat, start, end, clock, cloud):
    r, why, t = v4.guide(b, cat, start, end, clock, cloud)
    if r < start + 2:
        return r, why, t
    seed = cloud(start, b)
    n0 = support(b, seed).sum()
    # Avoid trusting the last proposal at a visibility break. Preserve stable
    # windows, but move before occlusion or shorten unstable, sparse spans.
    if cat.startswith("human") and all(z.get("static") for z in t if z["i"] <= r):
        return r, why, t
    if r - start >= 3 and why in (
        "Visible surface changed",
        "Less shared surface",
        "Check sparse cluster",
        "Displacement exceeds 8 m",
    ):
        r = start + max(2, (r - start) // 2)
        why = "Check before the visible surface changes"
    # Dense, supported targets retain the forward recommendation.
    if n0 >= 30 and min(h["n"] for h in t if h["i"] <= r) >= 18:
        return r, why, t
    # Compare reverse tracking with forward guesses before asking for a second click.
    # No labels or sensors past the forward search boundary.
    candidates = range(r, start + 1, -1)
    for j in candidates:
        cand = t[j - start - 1]["box"]
        if cand is None:
            continue
        last = cand
        ok = True
        for i in range(j - 1, start - 1, -1):
            fwd = b if i == start else t[i - start - 1]["box"]
            if fwd is None:
                ok = False
                break
            p = cloud(i, last)
            if i == j - 1:
                x, s = refine(last, p, cat)
            else:
                x, s = advance(
                    prev,
                    last,
                    clock(i + 2) - clock(i + 1),
                    clock(i + 1) - clock(i),
                    cat,
                    p,
                )
            tol = 0.4 if n0 < 35 else 0.85
            if s != "scan" or delta(x, fwd)[0] > tol or delta(x, fwd)[1] > 10:
                # Slow/sparse tracks can be checked by local surface agreement.
                seedp = cloud(i + 1, last)
                fixed, ratio = persistent(last, seedp[support(last, seedp)], p, cat)
                if fixed is None or ratio < 0.52 or delta(fixed, fwd)[0] > 0.38:
                    ok = False
                    break
                x = fixed
            prev, last = last, x
        if ok:
            return j, why if j == r else "Shorter interval after backward check", t
    return start + 1, "Backward tracking disagrees. Review manually.", t
