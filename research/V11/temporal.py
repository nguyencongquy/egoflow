"""Object-centric evidence, geometry only. Current scan determines the final six faces."""
import numpy as np
from scipy.spatial import cKDTree
from features import trajectory,smooth
from motion import yaw,turn,quat_from_yaw,R
from policy import enclosing,local_xyz,half
from v7 import surface

def model(obs,ts,cat,read):
    ids=sorted(obs)
    traj=trajectory(obs,ts,cat)
    floor_size=np.array([5.95,1.25,1.6] if 'bus' in cat else [3.1,1.12,1.35] if 'truck' in cat else [2.2,.92,.78])
    h=np.maximum(floor_size,np.percentile([half(obs[j]) for j in ids],94,axis=0))
    path=[];frames={}
    for i in ids:
        x=obs[i];p,ego=read(i,x)
        pos,ang,_=traj[i]
        # Anchor the hidden shape to the sensor-facing plane, not the visible centroid.
        axis=R(ang)[:2,:2]
        eye=(ego[:2]-x[0][:2])@axis
        offset=-np.sign(eye)*np.maximum(0,h[:2]-half(x)[:2])*np.clip(abs(eye)/h[:2]-.25,0,1)
        pos=np.array(x[0])+np.r_[axis@offset, h[2]-half(x)[2]]
        z=surface(p,x)
        if z is None:z=p[:,2]-pos[2]+h[2]
        frames[i]=(p,z,ang)
        path.append(pos)
    path=np.stack([smooth(ts[ids],c,s) for c,s in zip(np.array(path).T,[.55,.55,.19])],1)
    data={};trees={};vox=[]
    for i,ctr in zip(ids,path):
        p,z,ang=frames[i]
        base=(ctr,obs[i][1],quat_from_yaw(ang))
        q=local_xyz(p,base)
        m=(abs(q)<=h+[1.8,.65,.6]).all(1)
        p,q,z=p[m],q[m],z[m]
        # Limit contributions from stationary background outside the predicted footprint.
        evidence=(abs(q)<=h+[.36,.22,.25]).all(1)&(z>.015)
        shape=q[evidence]
        trees[i]=cKDTree(shape)
        if len(shape):vox.append(np.unique(np.rint(shape/.15).astype(int),axis=0))
        data[i]=(p,z,q,base)
    # Each scan gets at most one vote per voxel.
    cells,count=np.unique(np.vstack(vox),axis=0,return_counts=True) if vox else (np.empty((0,3)),np.empty(0))
    return data,trees,h,np.c_[cells*.15,count]

def bank(i,x,data,trees,h):
    p,z,q,base=data[i]
    prev=np.zeros(len(p));nxt=prev.copy()
    for j,tree in trees.items():
        if j==i:continue
        d=tree.query(q,distance_upper_bound=.52)[0]
        votes=np.exp(-.5*(d/.26)**2)/(1+abs(i-j)*.24)
        if j<i:prev+=votes
        else:nxt+=votes
    support=prev+nxt
    seed=(abs(local_xyz(p,x))<=half(x)+1e-6).all(1)
    seen=set()
    def emit(tag,m,axis):
        if m.sum()<6:return
        y=enclosing(p[m],axis)
        if y is None:return
        key=tuple(np.round([*y[0],*y[1],*y[2]],4))
        if key in seen:return
        seen.add(key)
        yield tag,y
    for cut in [.0,.085]:
        fg=z>cut
        for name,test in [('vote',support>.42),('both',(prev>.15)&(nxt>.15)),('loose',support>.13)]:
            ok=test&fg&(abs(q)<=h+[.55,.33,.26]).all(1)
            for axis in [x,base]:
                yield from emit(name,ok,axis)
                yield from emit('extend',ok|(seed&fg),axis)
        # Fit longitudinal limits separately. Keep only current returns inside the interval.
        strip=(abs(q[:,1])<h[1]+.15)&(abs(q[:,2])<h[2]+.25)&fg
        w=strip&(support>.32)&(abs(q[:,0])<h[0]+.7)
        if w.sum()<6:continue
        lo,hi=np.percentile(q[w,0],[1,99])
        for a,b in [(lo-.18,hi+.18),(lo-.10,lo+2*h[0]+.1),(hi-2*h[0]-.1,hi+.10),(-h[0],h[0])]:
            m=strip&(q[:,0]>=a)&(q[:,0]<=b)
            yield from emit('ends',m,x)
            yield from emit('ends',m,base)
    # Use a compact set of left/right endpoint hypotheses for asymmetric sparse views.
    s=local_xyz(p,x)
    within=(abs(s[:,1])<=half(x)[1]+.12)&(abs(s[:,2])<=half(x)[2]+.15)&(z>.02)
    for sign in (-1,1):
        e=sign*s[:,0]
        for pad in [.3,.85,1.7,3.5]:
            ext=within&(e>half(x)[0])&(e<=half(x)[0]+pad)&(support>.16)
            yield from emit('one_end',seed|ext,x)
    return

def evidence(i,x,data,trees):
    p,z,q,base=data[i]
    inside=(abs(local_xyz(p,x))<=half(x)+1e-6).all(1)
    if not inside.any():return [0.]*9
    pts=q[inside]
    votes=np.zeros((2,len(pts)))
    for j,tree in trees.items():
        if j!=i:votes[int(j>i)]+=tree.query(pts,distance_upper_bound=.32)[0]<.32
    a=pts[:,0]
    return [np.mean(votes[0]>0),np.mean(votes[1]>0),np.mean(votes.min(0)>0),np.mean(votes.sum(0)==0),
            np.mean(votes.sum(0)[a<=a.min()+.12]),np.mean(votes.sum(0)[a>=a.max()-.12]),
            np.mean(z[inside]<=0),a.min(),a.max()]
