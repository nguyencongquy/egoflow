"""Observation-only trajectory and cuboid proposals, no annotation access."""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from motion import yaw,turn,quat_from_yaw
from policy import enclosing,local_xyz,half
from v7 import surface

def smooth(t,v,scale):
    u=np.diff(t)/np.median(np.diff(t))
    def residual(z):
        a=np.diff(np.diff(z)/u)
        return np.r_[(z-v)/scale,a*2/scale,(z[[0,-1]]-v[[0,-1]])*30/scale]
    return least_squares(residual,v,loss='soft_l1',max_nfev=24).x

def trajectory(obs,ts,cat):
    ids=sorted(obs)
    t=ts[ids]
    ang=np.unwrap([yaw(obs[i][2]) for i in ids])
    long='bus' in cat
    halfsize=np.maximum(np.percentile([half(obs[i]) for i in ids],80,axis=0),
                        [5.9,1.25,1.55] if long else [3,1.1,1.3] if 'truck' in cat else [2.18,.91,.76])
    v=np.array([obs[i][0] for i in ids])
    path=np.stack([smooth(t,c,s) for c,s in zip(v.T,[.45,.45,.16])],axis=1)
    angles=smooth(t,ang,.045)
    return {i:(path[j],angles[j],halfsize) for j,i in enumerate(ids)}

def proposals(p,ego,x,state,neighbors,basepool):
    pos,ang,h=state
    z=surface(p,x)
    if z is None:z=p[:,2]-pos[2]+h[2]
    seed=(abs(local_xyz(p,x))<=half(x)+1e-6).all(1)
    oldyaw=yaw(x[2])
    seen=set()
    def unique(y):
        key=tuple(np.round([*y[0],*y[1],*y[2]],4))
        if key in seen:return False
        seen.add(key);return True
    for tag,y in [('old',x)]+basepool:
        if unique(y):yield tag,y
    prior=(pos,x[1],quat_from_yaw(ang))
    r=local_xyz(p,prior)
    # Shift search center away from observer for views that expose a single face.
    ray=local_xyz(np.asarray([ego]),prior)[0]
    bias=-np.sign(ray)*np.maximum(h-half(x),0)
    bias[2]=0
    anchors=[('state',np.zeros(3)),('face',bias*.92),('local',local_xyz(np.array([x[0]]),prior)[0])]
    for tag,offset in anchors:
        bound=(abs(r-offset)<=h+[.26,.14,.26]).all(1)
        for floor in [-.025,.06,.17]:
            m=bound&(z>floor)
            if m.sum()<6:continue
            pts=p[m]
            for a in [prior,x]:
                y=enclosing(pts,a)
                if y and unique(y):yield tag,y
    if seed.sum()<6:return
    near=cKDTree(p[seed]).query(p)[0]
    # Retain connected parts and test trimming one isolated extreme along each face.
    for width in [0.,.48,1.05]:
        m=(near<=width)&(z>0)
        if m.sum()<7:continue
        pts=p[m];q=local_xyz(pts,x)
        for axis in range(3):
            order=np.argsort(q[:,axis])
            for end in [order,order[::-1]]:
                d=abs(np.diff(q[end[:min(5,len(end))],axis]))
                n=int(np.argmax(d))
                if d[n]<.13:continue
                y=enclosing(pts[end[n+1:]],x)
                if y and unique(y):yield 'trim',y
    for off in [-.105,.105,-.052,.052,0.]:
        y=enclosing(p[seed],(x[0],x[1],quat_from_yaw(ang+off)))
        if y and unique(y):yield 'angle',y

def describe(p,x,state,neighbors,ego,pool):
    center,theta,h=state
    z=surface(p,x)
    if z is None:z=p[:,2]-center[2]+h[2]
    clouds=[]
    for b in neighbors:
        q=local_xyz(p,b)
    names=[];vec=[];masks=[]
    for tag,y in pool:
        q=local_xyz(p,y);s=half(y)
        dist=(abs(q)-s).max(1)
        m=dist<=1e-6;v=q[m];n=len(v)
        if n<2:continue
        shell=dist[(dist>1e-6)&(dist<.3)]
        diff=local_xyz(center[None],y)[0]
        a=yaw(y[2])
        feat=[np.log(n),*s,*(s/h),*abs(diff),abs(turn(a-theta)),np.linalg.norm(np.subtract(y[0],x[0])),abs(turn(a-yaw(x[2]))),len(shell)/n,(z[m]<0).mean(),np.min(z[m]),np.max(z[m]),np.linalg.norm(np.subtract(y[0],ego))]
        for j in range(3):
            w=np.sort(v[:,j])
            feat.extend([w[1]-w[0],w[-1]-w[-2],(w-w[0]<.1).mean(),(w[-1]-w<.1).mean(),np.max(np.diff(w))])
        for op in (min,max):
            for vals in [[np.linalg.norm(np.subtract(y[0],b[0])) for b in neighbors],[abs(turn(a-yaw(b[2]))) for b in neighbors],[np.linalg.norm(s-half(b)) for b in neighbors]]:
                feat.append(op(vals))
        names.append((tag,y));vec.append(feat);masks.append(m)
    mat=np.array(masks,float)
    counts=mat.sum(1)
    inter=mat@mat.T
    shared=inter/np.maximum.outer(counts,counts)
    for j,((tag,y),v) in enumerate(zip(names,vec)):
        yield tag,y,v+[shared[j,0],shared[j].mean(),(shared[j]>.90).mean(),counts[j]/counts[0],float(tag=='old')]
