"""Blind proposal generation. All coordinates global. No score or intermediate labels."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from policy import enclosing,local_xyz,half
from v7 import surface
from motion import yaw,turn,quat_from_yaw

def generate(p,ego,x,a,b,t,neighbors):
    theta=yaw(a[2])+t*turn(yaw(b[2])-yaw(a[2]))
    lin=(1-t)*np.array(a[0])+t*np.array(b[0])
    axes=(x[2],quat_from_yaw(theta))
    floor=surface(p,x)
    if floor is None:
        floor=p[:,2]-min(c[0][2]-c[1][2]/2 for c in (a,b,x))+.03
    prior=np.maximum.reduce([half(c) for c in (a,b,x)])
    prior=np.maximum(prior,[2.1,.9,.8])
    seen=set()
    # independent seeds for partial observations, nominal trajectory and adjacent scans
    for name,center,h in [('seed',x[0],half(x)+[1.15,.65,.45]),('path',lin,prior+[2.5,1,.55]),
                          ('adj',neighbors,prior+[1.25,.7,.45])]:
        if center is None:continue
        q=local_xyz(p,(center,x[1],axes[1]))
        roi=(abs(q)<=h).all(1)
        for cut in [0.,.10,.20]:
            ids=np.where(roi&(floor>cut))[0]
            if len(ids)<6:continue
            pts=p[ids]
            r=np.linalg.norm(pts[:,:2]-ego[:2],axis=1)
            for scale in [.32,.68]:
                # Extend vertical linkage with angular beam spacing. Bound depth jumps.
                z=pts.copy()
                z[:,2]*=.72
                u,v=cKDTree(z).query_pairs(1.18,output_type='ndarray').T
                near=np.minimum(r[u],r[v])
                d=np.linalg.norm(z[u]-z[v],axis=1)
                keep=(d<np.minimum(1.18,scale+.012*near))&(abs(r[u]-r[v])<scale+.006*near)
                edges=coo_matrix((np.ones(keep.sum()),(u[keep],v[keep])),shape=(len(z),len(z)))
                _,labels=connected_components(edges,directed=False)
                counts=np.bincount(labels)
                inside=(abs(local_xyz(pts,x))<=half(x)+.005).all(1)
                hits=np.bincount(labels,weights=inside,minlength=len(counts))
                dist=np.linalg.norm(q[ids]/h,axis=1)
                best=np.full(len(counts),np.inf)
                np.minimum.at(best,labels,dist)
                ranked=np.argsort(best-.55*np.log1p(hits)-.07*np.log1p(counts))
                for idx in ranked[counts[ranked]>=6][:2]:
                    m=labels==idx
                    variants=[('component',m)]
                    if name=='seed':
                        variants.append(('union',np.isin(labels,np.where((hits>=2)&(hits>=counts*.35))[0])))
                    for tag,sel in variants:
                        key=ids[sel].tobytes()
                        if key in seen:continue
                        seen.add(key)
                        for ai,axis in enumerate(axes):
                            y=enclosing(pts[sel],(x[0],x[1],axis))
                            if y is None or (half(y)>prior+[1.2,.5,.4]).any():continue
                            yield (name,cut,scale,tag,ai),y
    # Fragments can be disconnected. Use endpoint height and attitude to bridge disconnected returns.
    from scipy.spatial.transform import Rotation,Slerp
    axes2=Rotation.from_quat(np.array([a[2],b[2]])[:,[1,2,3,0]])
    qr=tuple(Slerp([0.,1.],axes2)(t).as_quat()[[3,0,1,2]])
    base=(x[0],x[1],qr)
    q=local_xyz(p,base)
    extent=np.maximum(half(x),np.minimum(prior,[3.,1.15,1.2]))
    bound=(abs(q)<=extent+[1.8,.55,.35]).all(1)
    seed=(abs(local_xyz(p,x))<=half(x)+1e-6).all(1)
    if seed.sum()<6:return
    near=cKDTree(q[seed]).query(q)[0]
    zlow=(1-t)*(a[0][2]-half(a)[2])+t*(b[0][2]-half(b)[2])
    for cut,above in enumerate([floor>.04,floor>.15,p[:,2]>zlow-.03,p[:,2]>zlow+.06]):
        for width,ok in enumerate([seed,near<.65,near<1.45,bound]):
            ids=np.where(bound&ok&above)[0]
            key=ids.tobytes()+b'fit'
            if key in seen or len(ids)<6:continue
            seen.add(key)
            for ai,axis in enumerate((qr,x[2])):
                y=enclosing(p[ids],(x[0],x[1],axis))
                if y is not None:yield ('bridge',cut,width,'union',ai),y
