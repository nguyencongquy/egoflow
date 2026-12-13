"""Two-anchor offline probe. Input contains no reference labels or track metadata."""
import numpy as np
from scipy.spatial import cKDTree
from policy import local_xyz, half, support, delta, enclosing

def overlap(a,b):
    def coverage(x,y):
        return np.isfinite(cKDTree(y).query(x,distance_upper_bound=.14)[0]).mean()
    return min(coverage(a,b),coverage(b,a))

def stable(a,b,left,right,cat):
    if not cat.startswith("vehicle") or delta(a,b)[1]>2:return None
    if delta(a,b)[0]>.18 or np.max(np.abs(half(a)-half(b)))>.14:return None
    A=left[support(a,left)];B=right[support(b,right)]
    if min(len(A),len(B))<30 or overlap(A,B)<.78:return None
    return A,B

def guarded(a,b,seeds,p,prior):
    if seeds is None or prior is None:return prior
    A,B=seeds
    # Measured points only. Both end surfaces must be recognizable in current scan.
    qa=local_xyz(p,a);qb=local_xyz(p,b)
    mask=((abs(qa)<=half(a)+.015).all(1)|(abs(qb)<=half(b)+.015).all(1))
    pts=p[mask]
    if len(pts)<30 or min(overlap(A,pts),overlap(B,pts))<.74:return prior
    cand=enclosing(pts,a)
    if cand is None or delta(prior,cand)[0]>.35:return prior
    m=support(prior,p);n=support(cand,p)
    if (m&n).sum()<.85*max(m.sum(),n.sum()):return prior
    # Only trim a protrusion outside both anchors. Do not chase small changes.
    if np.max(abs(local_xyz(p[m],a))-half(a))<.10:return prior
    if np.max(abs(local_xyz(p[m],b))-half(b))<.10:return prior
    return cand
