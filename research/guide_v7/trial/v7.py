"""Runtime. Only sensor points, user geometry, category and relative time."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import connected_components
import v6
from v6 import state
from policy import support,local_xyz,half,rot,delta,gaps,enclosing
from motion import ground

def surface(p,b):
    # Fit the road outside the footprint. Reject single-strip and curb-only estimates.
    q=local_xyz(p,b)
    h=half(b)
    ring=(abs(q[:,:2])-h[:2]).max(1)
    v=p[(ring>.18)&(ring<5.0)]-b[0]
    if len(v)<40:return None
    v[:,2]+=b[0][2]
    plane=ground(v,b[0][2]-.28*b[1][2])
    if plane is None:return None
    err=abs(v[:,2]-v[:,:2]@plane[:2]-plane[2])
    patch=v[err<.08]
    if len(patch)<30 or np.linalg.eigvalsh(np.cov(patch[:,:2].T))[0]<.35:return None
    tol=np.clip(.055+2*np.median(err[err<.08]),.065,.115)
    return p[:,2]-(p[:,:2]-b[0][:2])@plane[:2]-plane[2]-tol

def refine(x,p,cat,anchors=(),hand=False,ablation='full'):
    # A human box supported on all faces wins even if the plane is uncertain.
    if x is None:return None
    ped=cat.startswith('human')
    q=local_xyz(p,x)
    h=half(x)
    inside=(abs(q)<=h+1e-6).all(1)
    if inside.sum()<6:return x
    g=np.r_[h-q[inside].max(0),h+q[inside].min(0)]
    if hand and g.max()<=.10:return x
    plane=surface(p,x)
    valid=plane>0 if plane is not None and ablation!='cluster' else np.ones(len(p),bool)
    m=inside&valid
    if m.sum()<6 or m.sum()<.52*inside.sum():return x
    if ablation=='ground':
        return (enclosing(p[m],x) or x) if (m!=inside).any() else x
    # Connect adjacent scan lines without bridging separated vehicles.
    pad=np.array([.15,.12,.12]) if ped else np.array([.32,.20,.18])
    if hand:pad*=1.6
    take=(abs(q)<=h+pad).all(1)&valid&(q[:,2]>=-h[2]-(.18 if hand else .06))
    ids=np.flatnonzero(take)
    pts=q[ids]
    if len(pts)>2200:return x
    tree=cKDTree(pts/[1.,.82,1.35])
    pitch=np.median(tree.query(tree.data,k=2)[0][:,1])
    radius=np.clip(2.8*pitch,.22 if ped else .36,.38 if ped else .69)
    graph=tree.sparse_distance_matrix(tree,radius,output_type='coo_matrix')
    n,groups=connected_components(graph,directed=False)
    hits=np.bincount(groups[inside[ids]],minlength=n)
    main=hits.argmax()
    active=hits>=max(3,.16*m.sum())
    active[main]=True
    if hits[main]<.4*m.sum():return x
    if n>1 and hits[main]>.85*m.sum():active[:]=False;active[main]=True
    chosen=active[groups]
    # Limit outward growth to faces supported by the two endpoints.
    if anchors:
        offsets=np.array([rot(x[2]).T@(np.array(a[0])-x[0]) for a in anchors])
        bounds=np.array([half(a) for a in anchors])
        if np.max(abs(offsets))<2 and max(delta(a,x)[1] for a in anchors)<7:
            lo=(offsets-bounds).min(0)-.10
            hi=(offsets+bounds).max(0)+.10
            chosen &= inside[ids]|((pts>=lo)&(pts<=hi)).all(1)
        else:chosen &= inside[ids]
    elif not hand:chosen &= inside[ids]
    keep=ids[chosen]
    if len(keep)<6 or inside[keep].sum()<.77*m.sum():return x
    if len(keep)==inside.sum() and inside[keep].all() and g.max()<=.08:return x
    y=enclosing(p[keep],x)
    if not y or delta(x,y)[0]>(.48 if hand else .38):return x
    if hand and (np.any(np.array(y[1])<.5*np.array(x[1])) or len(keep)>1.8*m.sum()):return x
    # Recheck all returns inside the final projected prism.
    j=support(y,p)
    if (j&~valid).sum()>(inside&~valid).sum() or j.sum()>len(keep)*1.08:return x
    return y

def fit_anchor(b,p,cat):
    x,msg=v6.fit_anchor(b,p,cat)
    if max(gaps(b,p))<=.10:return b,msg
    y=refine(x,p,cat,hand=True)
    if y is x or delta(y,b)[0]>.5:return x,msg
    return y,"Xem bản fit"

def interval(b,p,a,c,cat,S,t):
    x,why=v6.interval(b,p,a,c,cat,S,t)
    if why!='scan':return x,why
    return refine(x,p,cat,(a,c)),why

def update(a,b,S,t,cat,p):
    x,why=v6.update(a,b,S,t,cat,p)
    return (refine(x,p,cat,(a,b)),why) if why=='scan' else (x,why)

def predict_unseen(a,b,S,h,cat):
    x=v6.predict_unseen(a,b,S,h,cat)
    if S.fixed or cat.startswith("human") or S.seconds<=0:return x
    # Reduce apparent motion arising from a face entering or leaving view.
    change=np.linalg.norm(np.subtract(a[1][:2],b[1][:2]))
    travel=np.linalg.norm(np.subtract(a[0][:2],b[0][:2]))
    if change<.25 or travel>2.5 or change<.85*travel:return x
    weight=min(.65,.35*change/(travel+.1))
    return (tuple(np.array(x[0])*(1-weight)+np.array(b[0])*weight),x[1],x[2])
