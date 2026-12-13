"""LiDAR features only. Does not import reference labels or scores."""
import numpy as np
from scipy.spatial import cKDTree
from policy import local_xyz,half,support,delta,enclosing
from motion import yaw,turn,quat_from_yaw
from v7 import surface
from bidir import candidates,solve
from strip import strips

def propose(a,b,cat,ts,read,old):
    paths=candidates(a,b,cat,ts,read)
    fw,bw=solve(paths,ts) if paths else ({},{})
    bands=strips(a,b,ts,cat,read)
    rows=[]
    for j,x in old.items():
        p=read(j,x[0],15.)
        # Proposal pool does not alter the original or endpoints.
        prev=old.get(j-1,a if j==1 else None)
        nxt=old.get(j+1,b if j==len(ts)-2 else None)
        both=paths[j][fw[j]][1] if j in fw and fw[j]==bw.get(j) else None
        strip=bands[j][0] if bands else None
        alt={'old':x,'bidir':both,'strip':strip}
        # Recompute six extrema with different LiDAR evidence. Avoid 2D back-projection.
        q=local_xyz(p,x);h=half(x)
        ids=np.flatnonzero((abs(q)<=h+[.55,.38,.32]).all(1))
        d=surface(p,x)
        raw=p[ids];local=q[ids]
        orig=support(x,raw)
        ok=(d[ids]>0) if d is not None else (local[:,2]>=-h[2]-.04)
        near=cKDTree(raw[orig]).query(raw)[0]<.34
        for tag,sel in [('grow',ok&near),('plane',ok&orig)]:
            alt[tag]=enclosing(raw[sel],x)
        if orig.sum()>=10:
            v=raw[orig]
            dist=cKDTree(v).query(v,k=3)[0][:,-1]
            alt['core']=enclosing(v[dist<max(.22,3*np.median(dist))],x)
        expected=yaw(a[2])+ts[j]*turn(yaw(b[2])-yaw(a[2]))
        alt['align']=enclosing(raw[orig],(x[0],x[1],quat_from_yaw(expected)))
        if delta(a,b)[0]<2.5 and delta(a,b)[1]<5:
            alt['ends']=enclosing(p[support(a,p)|support(b,p)],a)
        # No score-target features. All geometry compared in meters and degrees.
        seed_p,seed_d=p,d
        uniq=[]
        for tag,y in alt.items():
            if y is None:continue
            if any(delta(y,t)[0]<.015 and delta(y,t)[1]<.35 and np.max(abs(np.subtract(y[1],t[1])))<.025 for t in uniq):continue
            uniq.append(y)
            if tag in ('bidir','strip','ends'):
                p=read(j,y[0],15.);d=surface(p,y)
            else:p,d=seed_p,seed_d
            feats=describe(y,p,d,a,b,prev,nxt,expected,both,strip,cat)
            yield j,tag,y,feats

def describe(y,p,d,a,b,prev,nxt,heading,both,strip,cat):
    h=half(y);q=local_xyz(p,y)
    m=(abs(q)<=h+1e-6).all(1)
    v=q[m];n=len(v)
    f=dict(n=np.log1p(n),volume=np.prod(y[1]),car=int(cat=='vehicle.car'),bus=int('bus' in cat),truck=int('truck' in cat),span=delta(a,b)[0],angle=delta(a,b)[1],angle_err=abs(np.degrees(turn(heading-yaw(y[2])))))
    f.update(width=y[1][0],length=y[1][1],height=y[1][2],ground=(d[m]<=0).mean() if d is not None and n else -1)
    d3=cKDTree(v).query(v,k=3)[0][:,-1] if n>=3 else np.ones(1)*10
    f.update(iso=float((d3>.45).mean()),dmax=d3.max(),dmed=np.median(d3))
    halo=(abs(q)<=h+.25).all(1)&~m
    f['shell']=halo.sum()/max(1,n)
    faces=[];spill=[]
    for axis in range(3):
        for sgn in [-1,1]:
            z=q[:,axis]*sgn-h[axis]
            face=(m&(z>-.08)).sum()
            side=(halo&(z>0)&(z<.18)).sum()
            faces.append(face);spill.append(side/max(1,face))
            f[f'f{axis}_{sgn}']=face/max(n,1)
            f[f's{axis}_{sgn}']=side/max(n,1)
    f.update(weak=sum(v<=1 for v in faces),spill=max(spill))
    for name,o in [('prev',prev),('next',nxt),('fwdrev',both),('band',strip)]:
        f[name+'_dist'],f[name+'_angle']=delta(y,o) if o else (-1,-1)
        f[name+'_size']=np.linalg.norm(np.subtract(y[1],o[1])) if o else -1
    if prev and nxt:
        f['jitter']=np.linalg.norm(np.add(prev[0],nxt[0])-2*np.array(y[0]))
        f['yaw_jump']=delta(prev,y)[1]+delta(nxt,y)[1]-delta(prev,nxt)[1]
    else:f.update(jitter=-1,yaw_jump=-1)
    return f
