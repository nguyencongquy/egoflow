"""CPU assisted drafts. Only scan records and explicit anchors enter inference."""
import numpy as np,math
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from functools import lru_cache
from pathlib import Path
from n1_02b.contract import yaw_from_quat as yaw,quat_mul,quat_from_yaw
def rot(q):return Rotation.from_quat(np.roll(q,-1)).as_matrix()
def mul(a,b):return np.einsum('ni,ij->nj',a,b)
@lru_cache(48)
def scan(path,tf):
 p=np.fromfile(path,np.float32).reshape(-1,5)[:,:3]
 for q,t in tf:p=mul(p,rot(q).T)+t
 assert np.isfinite(p).all()
 return p,cKDTree(p[:,:2])
def local(f,root,b,pad):
 p,tree=scan(str(Path(root)/f['path']),tuple((tuple(f[z]['rotation']),tuple(f[z]['translation'])) for z in ['calib','ego']))
 q=p[tree.query_ball_point(b[0][:2],np.linalg.norm(b[1][:2])/2+pad)]
 return mul(q-b[0],rot(b[2]))
def half(b):return np.array(b[1])[[1,0,2]]/2
def support(p,b):return int((np.abs(p)<=half(b)).all(axis=1).sum())
def template(f,root,b):
 p=local(f,root,b,.1); h=half(b)
 x=p[(np.abs(p)<=h).all(axis=1)&(p[:,2]>-h[2]+.20)]
 return x[::max(1,math.ceil(len(x)/200))]
def plane(p,b):
 h=half(b);d=np.max(abs(p[:,:2])-h[:2],axis=1)
 q=p[(d>.2)&(d<1.6)&(np.abs(p[:,2]+h[2])<.28)]
 if len(q)<20 or len(set(map(tuple,q[:,:2]>0)))<3:return 0,'weak'
 x=np.c_[q[:,:2],np.ones(len(q))]
 if np.linalg.cond(x)>15:return 0,'narrow'
 a=np.linalg.lstsq(x,q[:,2],rcond=None)[0]; z=float(a[2]+h[2])
 if np.linalg.norm(a[:2])>.09 or np.quantile(abs(np.einsum("ij,j->i",x,a)-q[:,2]),.8)>.065 or abs(z)>.12:return 0,'unstable'
 return z,'plane'
def fit(f,root,b,x):
 p=local(f,root,b,2.5);h=half(b);n=support(p,b)
 y=p[(np.abs(p[:,:2])<h[:2]+1.35).all(axis=1)&(p[:,2]>-h[2]+.2)&(p[:,2]<h[2]+.12)]
 info=dict(raw=n,template=len(x),near=len(y),reason='weak',ground='skip',after=n)
 if len(x)<14 or len(y)<14:return b,b,info
 tree=cKDTree(y)
 def loss(q):
  d,j=tree.query(q);return float(np.mean(np.minimum(d,.65)**2)),d,j
 base=loss(x)[0]
 if base<.018:info['reason']='stable';return b,b,info
 def transform(delta):
  a,c,r=delta;co,si=np.cos(r),np.sin(r)
  return mul(x,np.array([[co,si,0],[-si,co,0],[0,0,1]]))+[a,c,0]
 shifts=np.array([[0,0,0],[.55,0,0],[-.55,0,0],[1.1,0,0],[-1.1,0,0],[0,.5,0],[0,-.5,0]])
 ds=tree.query(x[None,:,:]+shifts[:,None,:])[0];cost=np.mean(np.minimum(ds,.65)**2,axis=1)
 best,second=np.argsort(cost)[:2];delta=shifts[best].copy()
 info.update(base=base,margin=float(cost[second]-cost[best]))
 for _ in range(5):
  q=transform(delta);loss1,d,j=loss(q);ok=d<.55
  if ok.sum()<12:return b,b,info
  u=q[ok,:2]; v=y[j[ok],:2];e=v-u
  angle=np.clip(np.sum(u[:,0]*e[:,1]-u[:,1]*e[:,0])/(np.sum(u*u)+.01),-.03,.03)
  delta+=np.r_[np.median(e,axis=0),angle]
 q=transform(delta);err,d,j=loss(q);ok=d<.28
 info.update(residual=err,overlap=float(ok.mean()),delta=delta.tolist())
 if ok.mean()<.62 or len(np.unique(j[ok]))<10 or np.linalg.norm(np.ptp(q[ok,:2],axis=0))<.85:info['reason']='poor_overlap';return b,b,info
 if best!=0 and info['margin']<.012:info['reason']='ambiguous';return b,b,info
 if err>.55*base or np.linalg.norm(delta[:2])>1.32 or abs(delta[2])>.12:info['reason']='guard';return b,b,info
 c=np.array(b[0])+np.dot(rot(b[2]),np.r_[delta[:2],0])
 r=quat_mul(quat_from_yaw(float(delta[2])),b[2]); bb=(tuple(c),b[1],r)
 pp=local(f,root,bb,2); nn=support(pp,bb)
 if nn<max(12,n*.85):info['reason']='lost';return b,b,info
 z,g=plane(pp,bb);bc=(tuple(c+[0,0,z]),b[1],r)
 info.update(reason='update',ground=g,dz=z,after=nn)
 return bb,bc,info
