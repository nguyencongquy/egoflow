from raw import *
from scipy.stats import theilslopes
def wrap(x):return (x+90)%180-90
def measure(sc,key,i):
 g=sc['truth'][key][i][0];p=local(sc['frames'][i],DATA,g,1);h=half(g)
 r=p[(abs(p)<=h+[.03,.03,0]).all(1)&(p[:,2]>.06)&(p[:,2]<.62)]
 if len(r)<10:return
 w=mul(r,rot(g[2]).T)+g[0];e,b=np.linalg.eigh(np.cov(w[:,:2].T))
 return np.median(w[:,:2],axis=0),np.degrees(np.arctan2(*b[:,1][::-1]))+90,e[1]/e[0],len(w)
def windows():
 for name,sc in ds.items():
  for key,seq in sc['truth'].items():
   if 'pedestrian' not in next(iter(seq.values()))[1]:continue
   m={i:measure(sc,key,i) for i,a in seq.items() if a[3]>30}
   for i in m:
    if not all(m.get(j) for j in range(i,i+7)):continue
    seq2=[m[j] for j in range(i,i+7)]
    x=np.array([r[0] for r in seq2]);d=x[-1]-x[0];length=np.linalg.norm(d)
    if length<2:continue
    a=np.degrees(np.arctan2(*d[::-1]));err=np.array([wrap(r[1]-a) for r in seq2]);ratio=np.array([r[2] for r in seq2])
    yield round(np.median(abs(err))+np.max(abs(err))*.25,1),name,key,i,a,err,ratio
if __name__=='__main__':
 for score,name,key,i,a,err,r in sorted(windows())[:8]:print(score,name,key,i,round(a),err.round(),r.round(1))
