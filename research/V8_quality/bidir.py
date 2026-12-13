"""Offline two-keyframe association. No annotation data, scene names or reference masks."""
import numpy as np
from scipy.spatial import cKDTree
from sklearn.cluster import DBSCAN
from motion import ground, yaw, turn, quat_from_yaw
from policy import enclosing, half, local_xyz, support

def candidates(a,b,cat,ts,cloud):
    A,B=np.array(a[0]),np.array(b[0])
    length=np.linalg.norm((B-A)[:2])
    if length<4 or not cat.startswith('vehicle'):return None
    bus='bus' in cat; truck='truck' in cat
    expected=np.array([2.6,12,3.5] if bus else [2.4,6.,3.4] if truck else [1.85,4.5,1.65])
    w,l,h=expected
    u=yaw(a[2]);angle=turn(yaw(b[2])-u)
    vec=lambda t:np.array([np.cos(t),np.sin(t),0])
    sign=1 if np.dot(vec(u)+vec(u+angle),B-A)>=0 else -1
    tangent=lambda t:sign*vec(t)*length
    samples=np.linspace(0,1,161)
    def xyz(s):
        if abs(angle)<.15:return A+(B-A)*s
        return A+(B-A)*(3*s*s-2*s**3)+tangent(u)*s*(1-s)**2-tangent(u+angle)*s*s*(1-s)
    curve=np.array([xyz(s) for s in samples])
    route=cKDTree(curve[:,:2])
    def node(s,x,cost,points):
        return (s,x,cost,points)
    def anchor(s,x,p):
        return [node(s,x,0,p[support(x,p)])]
    raw=[cloud(i,xyz(t),min(40.,length*.42+13)) for i,t in enumerate(ts)]
    trees=[cKDTree(p) for p in raw]
    result=[anchor(0,a,raw[0])]
    for i,t in enumerate(ts[1:-1],1):
        p=raw[i];dist,j=route.query(p[:,:2])
        win=min(.48,2.3*t,2.3*(1-t))
        m=(dist<l*.5+3)&(abs(samples[j]-t)<win+(l*.5+1)/length)
        p=p[m];origin=xyz(t)
        v=p-origin;v[:,2]=p[:,2]
        plane=ground(v,origin[2]-.2*h)
        z=v[:,2]-(plane[0]*v[:,0]+plane[1]*v[:,1]+plane[2] if plane is not None else origin[2]-.5*h)
        pts=p[(z>.105)&(z<h+.55)]
        states=[]
        if len(pts)>=6:
            # Local sampling density changes with range. Compare both adjacent scans in global coordinates.
            dyn=(trees[i-1].query(pts)[0]>.18)&(trees[i+1].query(pts)[0]>.18)
            for take in [np.ones(len(pts),bool),dyn]:
                ids=np.where(take)[0]
                if len(ids)<6:continue
                cells,ix,inv=np.unique(np.floor(pts[ids,:2]/.10),axis=0,return_index=True,return_inverse=True)
                labels=DBSCAN(eps=.72 if bus else .56,min_samples=2).fit_predict(pts[ids[ix],:2])[inv.reshape(-1)]
                for label in range(labels.max()+1):
                    indexes=ids[labels==label];q=pts[indexes]
                    if len(q)<6 or np.ptp(q[:,2])<.12:continue
                    mid=(q.max(0)+q.min(0))*.5
                    gap,k=route.query(mid[:2]);s=samples[k]
                    if abs(s-t)>win+.05 or gap>l*.38+1.8:continue
                    theta=u+angle*s
                    # Estimate a visible face orientation from a grid around the expected heading.
                    turns=np.deg2rad(np.arange(-24,25,2)) if abs(angle)>.2 else np.deg2rad([0,-4,4])
                    angles=turns+theta
                    X,Y=q[:,0,None]-mid[0],q[:,1,None]-mid[1]
                    widths=np.ptp(-X*np.sin(angles)+Y*np.cos(angles),axis=0)
                    lengths=np.ptp(X*np.cos(angles)+Y*np.sin(angles),axis=0)
                    cost=widths/w+.25*lengths/l+abs(turns)*.85
                    theta=angles[cost.argmin()]
                    x=enclosing(q,(tuple(mid),tuple(expected),quat_from_yaw(theta)))
                    if x is None:continue
                    ratio=np.array(x[1])/expected
                    if ratio.max()>1.36:continue
                    score=1.5*abs(s-t)+.25*gap+np.mean(abs(1-ratio))+.7*(1-dyn[indexes].mean())+.45*min(1,12/len(q))
                    if any(np.linalg.norm(np.subtract(o[1][0],x[0]))<.18 for o in states):continue
                    states.append(node(s,x,score,q))
        result.append(sorted(states,key=lambda r:r[2])[:9])
    result.append(anchor(1,b,raw[-1]))
    return result

def solve(states,ts):
    # Second-order shortest path with two endpoint constraints and bounded skips.
    def one_way(direction):
        order=list(range(len(ts)))[::direction]
        paths={(None,(order[0],0)):(0.,[(order[0],0)])}
        for ii,i in enumerate(order[1:],1):
            options={}
            for (prev,cur),(val,path) in paths.items():
                j,k=cur
                if abs(i-j)>4:continue
                s,x,_,_=states[j][k];dt=abs(ts[i]-ts[j])
                for m,(r,y,local,_) in enumerate(states[i]):
                    rate=(r-s)*direction/dt
                    if rate<-.7 or rate>3.7:continue
                    vel=np.subtract(y[0],x[0])/dt
                    change=abs(turn(yaw(y[2])-yaw(x[2])))
                    score=local+.43*abs(rate-1)+.8*change+.18*np.linalg.norm(np.subtract(x[1],y[1]))
                    if prev:
                        pj,pk=prev;old=states[pj][pk][1]
                        v0=np.subtract(x[0],old[0])/abs(ts[j]-ts[pj])
                        score+=.075*min(42,np.linalg.norm(vel-v0))
                    key=(cur,(i,m))
                    total=val+score+3.1*(abs(i-j)-1)
                    if key not in options or total<options[key][0]:options[key]=(total,path+[(i,m)])
            paths={k:v for k,v in paths.items() if abs(k[1][0]-i)<4}
            paths.update(options)
        final=[v for k,v in paths.items() if k[1][0]==order[-1]]
        return dict(min(final)[1]) if final else {}
    return one_way(1),one_way(-1)
