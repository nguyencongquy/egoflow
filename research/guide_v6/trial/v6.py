"""Separated latent motion state and scan-only annotation geometry."""
from dataclasses import dataclass
import numpy as np
import math
from scipy.spatial import cKDTree
from motion import R,turn,yaw,quat_mul,quat_from_yaw,forecast,ground
from policy import local_xyz,enclosing,support,delta,gaps,half,rot
import proposal as v5

def registered_shift(a,b,A,B):
    """Translation-only robust ICP. Anchor orientation fixes rotational ambiguity."""
    d=np.subtract(b[0],a[0])
    if min(len(A),len(B))<6:return d,0.
    t=rot(b[2]).dot(rot(a[2]).T)
    src=np.einsum('ni,ji->nj',A-a[0],t)+a[0]
    tree=cKDTree(B)
    def fit(start):
        u=start.copy()
        for _ in range(6):
            v=src+u
            err,j=tree.query(v)
            keep=err<.48
            if keep.sum()<4:break
            step=np.median(B[j[keep]]-v[keep],axis=0)
            u+=step
            if np.linalg.norm(step)<.005:break
        x=tree.query(src+u)[0];y=cKDTree(src+u).query(B)[0]
        return u,float(.5*(np.exp(-(x/.22)**2).mean()+np.exp(-(y/.22)**2).mean()))
    choices=[fit(d)]
    if np.linalg.norm(d)<2.7:choices.append(fit(np.zeros(3)))
    # Stable longitudinal faces can disambiguate visible-center changes.
    diff=(half(b)-half(a))
    if abs(diff[0])>.14:
        for sign in [-1,1]:choices.append(fit(d+sign*rot(b[2])[:,0]*diff[0]))
    return max(choices,key=lambda z:z[1])

@dataclass(frozen=True)
class State:
    origin: tuple
    shift: tuple
    angle: float
    seconds: float
    quality: float
    fixed: bool
    def center(self,t):
        return np.asarray(self.origin)+np.asarray(self.shift)*(t/self.seconds)
    def velocity(self):
        return np.asarray(self.shift)/self.seconds

def state(a,b,dt,p0,p1,cat):
    if dt<=0:raise ValueError('Non-monotonic timestamps')
    A=p0[support(a,p0)];B=p1[support(b,p1)]
    raw=np.subtract(b[0],a[0])
    w=turn(yaw(b[2])-yaw(a[2]))
    u,q=registered_shift(a,b,A,B)
    ped=cat.startswith('human')
    close=0.
    if min(len(A),len(B))>=6:
        close=min((cKDTree(A).query(B)[0]<.28).mean(),(cKDTree(B).query(A)[0]<.28).mean())
    fixed=bool(abs(w)<.09 and np.linalg.norm(raw[:2])<2.6 and (close>.48 or (q>.38 and np.linalg.norm(u[:2])<.16)) and (not ped or np.linalg.norm(raw[:2])<.16))
    if fixed:u=np.zeros(3);w=0.
    elif q<.28 or np.linalg.norm(u-raw)>1.8 or ped:u=raw
    else:u=q*u+(1-q)*raw
    return State(tuple(a[0]),tuple(u),float(w),dt,q,fixed)

def predict_unseen(a,b,S,h,cat):
    """No target XYZ. A future prior is never a confirmed annotation."""
    if S.fixed:return b
    d=np.array(S.shift)
    speed=np.linalg.norm(d[:2])/S.seconds
    if speed<1.5 or cat.startswith('human'):return forecast(a,b,S.seconds,h,cat)
    d[2]=np.clip(d[2],-.06*np.linalg.norm(d[:2]),.06*np.linalg.norm(d[:2]))
    w=np.clip(S.angle/S.seconds,-.55,.55)
    if abs(w)<.04:w=0.
    axis=R(yaw(b[2])-.5*w*S.seconds)
    v=axis.T.dot(d)/S.seconds
    if v[0]>0 and abs(v[1])<.35*v[0]:v[1]*=.35
    duration=7.5 if speed>4 else 2.4
    travel=-duration*math.expm1(-h/duration)
    theta=w*min(1.6,h)
    shift=R(.5*(theta+w*S.seconds)).dot(axis.dot(v))*travel
    return tuple(np.array(b[0])+shift),b[1],tuple(quat_mul(quat_from_yaw(theta),b[2]))

def fit_anchor(b,p,cat):
    """Only return previews. Preserve originals with measured support."""
    x,msg=v5.suggest(b,p,cat)
    if msg=='Xem bản fit' or max(gaps(b,p))<=.10:return x,msg
    # Small corrections using original orientation, no expansion into empty space.
    m=support(b,p)
    if m.sum()<12 or max(gaps(b,p))>.35:return b,msg
    y=enclosing(p[m],b)
    if y is None or delta(b,y)[0]>.15 or min(np.divide(y[1],b[1]))<.79:return b,msg
    if (support(y,p)!=m).any():return b,msg
    return y,'Xem bản fit'

def measured(b,p,a,c,cat,S,t,prior):
    """Candidate from global pose and anchor surfaces. Only current XYZ supplies extents."""
    x,status=prior
    if S is None or abs(S.angle)>.13:return prior
    ped=cat.startswith('human')
    if not S.fixed and S.quality<.34:return prior
    if not S.fixed and np.linalg.norm(S.shift)>3 and status=='scan':return prior
    if status=='scan' and support(x,p).sum()>=55 and delta(x,b)[0]<.5:return prior
    # Transport support bounds from both observations into the latent coordinate frame.
    O=S.center(t)
    M=rot(b[2])
    q=np.einsum('ni,ij->nj',p-O,M)
    offset=np.array([M.T.dot(np.subtract(a[0],S.origin)),M.T.dot(np.subtract(c[0],S.center(S.seconds)))])
    ext=np.array([half(a),half(c)])
    lo=(offset-ext).min(0);hi=(offset+ext).max(0)
    if np.max(hi-lo)>15:return prior
    extra=np.array([.13,.1,.10]) if ped else np.array([.19,.12,.16])
    take=((q>=lo-extra)&(q<=hi+extra)).all(1)&(q[:,2]>=lo[2]-.055)
    if take.sum()<6:return prior
    # Reject isolated background outside the anchor envelope.
    v=p[take];qq=q[take]
    core=((qq>=lo-.05)&(qq<=hi+.05)).all(1)
    if core.sum()>=6:
        same=cKDTree(v[core]).query(v)[0]<(.23 if ped else .55)
        v=v[same]
    y=enclosing(v,b)
    if y is None or delta(y,b)[0]>(.5 if ped else 1.65):return prior
    if status=='scan':
        m=support(x,p);n=support(y,p)
        common=(m&n).sum()
        if common>=.94*max(m.sum(),n.sum()) and delta(x,b)[1]<3:return prior
        if common<.4*m.sum() and delta(x,b)[0]<.5:return prior
        if n.sum()<.65*m.sum() and delta(x,b)[0]<.65:return prior
        if not S.fixed and delta(x,b)[0]<.40:return prior
    return y,'scan'

def interval(b,p,a,c,cat,S,t):
    return measured(b,p,a,c,cat,S,t,v5.between(b,p,cat,a,c))

def update(a,b,S,t,cat,p):
    prior=predict_unseen(a,b,S,t,cat)
    raw=v5.refine(prior,p,cat)
    if S.fixed:
        return measured(b,p,a,b,cat,S,S.seconds+t,raw)
    return raw
