from audit import *
def floor(k,i,g,h):
 p=local(ds[cases[int(k)-1]['scene']]['frames'][i],DATA,g,6)
 d=np.max(abs(p[:,:2])-h[:2],axis=1)
 v=p[(d>.2)&(d<4.8)&(abs(p[:,2]+h[2])<.53)]
 if len(v)<12:return None,0,0
 x=np.c_[v[:,:2],np.ones(len(v))];y=v[:,2]
 idx=np.random.default_rng(14).integers(len(v),size=(320,3));idx=idx[abs(np.linalg.det(x[idx]))>1.]
 U=np.linalg.solve(x[idx],y[idx,:,None] if False else y[idx][...,None])[:,:,0]
 U=U[(np.linalg.norm(U[:,:2],axis=1)<.105)&(abs(U[:,2]+h[2])<.41)]
 if len(U)==0:return None,0,0
 res=abs(mul(x,U.T)-y[:,None])
 u=U[np.argmax((res<.055).sum(0))]
 for _ in range(3):
  m=abs(height(v,u))<.065
  u=np.linalg.lstsq(x[m],y[m],rcond=None)[0]
 return u,int(m.sum()),round(np.linalg.cond(x[m]),2)
if __name__=='__main__':
 for k,i,a,g,h,q,s,z,o,n in frames():
  if not a['fit']:continue
  u,t,c=floor(k,i,g,h)
  if u is None:print(k,i,'NA');continue
  r=height(q,u);d=np.median(r[s]-z[s])
  if abs(d)>.04 or n<15 or min(r[s])<.07:print(k,i,t,c,round(d,2),round(min(r[s]),2),sum(s&(r<.09)))
