exec(open('inputs.py').read())
import pandas as pd,v7
from pathlib import Path
dest=Path('../V8_research')
f=pd.read_csv('paired.csv').query("task=='L'")
lookup={c['id']:c for c in cases}
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
out=[]
# Each probe sees only two input boxes, their times, and current sensor XYZ.
def static_probes(a,b,scans,cat):
 C=np.add(a[0],b[0])*.5
 ref=(tuple(C),a[1],a[2])
 lo=np.min([local(np.array([z[0]]),ref)[0]-half(z) for z in [a,b]],axis=0)
 hi=np.max([local(np.array([z[0]]),ref)[0]+half(z) for z in [a,b]],axis=0)
 env=(tuple(C+rot(a[2]).dot((lo+hi)/2)),tuple((hi-lo)[[1,0,2]]),a[2])
 lists={};bounds=[]
 for i,p in scans.items():
  q=local(p,ref)
  m=((q>=lo-[.23,.18,.075])&(q<=hi+[.23,.18,.16])).all(1)
  d=v7.surface(p,env)
  clean=m if d is None else m&(d>0)
  lists[i]=(q,m,clean)
  if clean.sum()>=6:bounds.append(np.stack([q[clean].min(0),q[clean].max(0)]))
 low,high=lo,hi
 if len(bounds)>=6:
  low=np.minimum(lo,np.quantile(np.array(bounds)[:,0],.25,axis=0))
  high=np.maximum(hi,np.quantile(np.array(bounds)[:,1],.75,axis=0))
 ret={}
 for i,(q,m,clean) in lists.items():
  p=scans[i]
  opts=[((q>=lo-.015)&(q<=hi+.015)).all(1),clean,clean&((q>=low-.035)&(q<=high+.035)).all(1)]
  ret[i]=[enclosing(p[sel],a) for sel in opts]
 return ret
for k,d in f.groupby('case'):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0]);N={i:sc['truth'][tr][i][0] for i in range(l,r+1)}
 a,b=[proxy(raw(i)[0],N[i]) for i in (l,r)]
 shift,angle=delta(a,b)
 gate=shift<2.5 and angle<3 and cat.startswith('vehicle')
 res=static_probes(a,b,{i:cloud(i,a) for i in range(l+1,r)},cat) if gate else {}
 G={i:proxy(raw(i)[0],N[i]) for i in range(l+1,r)}
 P={i:cloud(i,g) for i,g in G.items() if g}
 for e in d.itertuples():
  i=e.i
  base=pred.get((k,i))
  row=dict(case=k,i=i,gate=gate,shift=shift,angle=angle,valid=e.valid,base=e.B_pass)
  for mode,x in zip(['union','expand','consensus'],res.get(i,[None]*3)):
   if x is None:x=base
   row[mode]=evaluate(i,x)[0]
   row[mode+'_emit']=int(x is not None)
   row[mode+'_risk']=0
   if x and G[i]:
    p=P[i];m=mask(p,x);hits=mask(p,G[i])&m
    if hits.sum()<.2*m.sum():
     row[mode+'_risk']=int(any((m&mask(p,seq[i][0])).sum()>=max(4,.5*m.sum()+.01) for t,seq in sc['truth'].items() if t!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],x[0]))<15))
  out.append(row)
u=pd.DataFrame(out);u.to_csv(dest/'probe.csv',index=False)
print('gate',u.gate.sum()/15)
for m in ['union','expand','consensus']:
 print(m,u[m].sum(),sum(u[m]>u.base),sum(u[m]<u.base),u.groupby('case')[m].min().sum(),u[m+'_risk'].sum(),u.query('valid==0')[m+'_emit'].sum())
