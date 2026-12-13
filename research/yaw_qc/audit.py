from raw import *
D=load('../scan_only/plot.json')
def frames():
 for k,seq in D.items():
  c=cases[int(k)-1];sc=ds[c['scene']]
  for a in seq:
   i=a['row']['frame'];j=str(i)
   if j in boxes[k]:p,h,g=get(k,i)
   else:g=sc['truth'][c['track']][i][0];h=half(g);p=local(sc['frames'][i],DATA,g,3)
   u,n=ground(p,h)
   mask=(abs(p)<h+[1.,.9,.55]).all(1)
   q=p[mask];assert not len(q) or np.max(abs(q-np.array(a['p'])[:,:3]))<.00001
   s=np.array(a['p']).reshape(-1,4)[:,3]>0
   world=mul(q,rot(g[2]).T)+g[0];other=np.zeros(len(q),bool)
   for key,seq in sc['truth'].items():
    if key==c['track'] or i not in seq:continue
    b=seq[i][0]
    if np.linalg.norm(np.subtract(b[0],g[0]))<20:other|=(abs(mul(world-b[0],rot(b[2])))<=half(b)).all(1)
   d=np.max(abs(p[:,:2])-h[:2],axis=1)
   ctx=(d>.15)&(d<2.6)
   for _ in range(4):
    v=p[ctx&(abs(height(p,u))<.075)]
    if len(v)>=15 and np.linalg.cond(np.c_[v[:,:2],np.ones(len(v))])<18:u=np.linalg.lstsq(np.c_[v[:,:2],np.ones(len(v))],v[:,2],rcond=None)[0]
   z=height(q,u)
   yield k,i,a,g,h,q,s,z,other,len(v)
def R(deg):return rot(quat_from_yaw(float(np.radians(deg))))
def yawfit(r):
 def score(t):
  x=mul(r,R(t));return np.prod(np.ptp(x[:,:2],axis=0))
 t=min(np.arange(-12,12.1,.25),key=score)
 return t,round(100*(1-score(t)/score(0)),1)
if __name__=='__main__':
 for k,i,a,g,h,q,s,z,o,n in frames():
  if not a['fit']:print(k,i,'-',n,((abs(q)<=h).all(1)&(z>.12)&~o).sum());continue
  t,v=yawfit(q[s]);print(k,i,n,round(z[s].min()*100),sum(s&(z<.12)),sum(o&s),t,v)
