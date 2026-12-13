exec(open('inputs.py').read())
from motion import ground
import pandas as pd
rows=[]
lookup={c['id']:c for c in cases}
for group in '0XZ':
 cache={}
 for k,task,l,r,i,arm,x in load(group+'/boxes.json'):
  if task not in ('I','T','L','noise') or arm=='C':continue
  c=lookup[k];sc=ds[c['scene']];tr=c['track']
  if (k,i) not in cache:
   b=sc['truth'][tr][i][0];p=cloud(i,b)
   near=np.zeros(len(p),bool)
   for t,seq in sc['truth'].items():
    if t!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],b[0]))<18:near|=mask(p,seq[i][0])
   v=p-np.array(b[0]);v[:,2]=p[:,2]
   u=ground(v,b[0][2]-.25*b[1][2])
   road=None if u is None else abs(v[:,2]-v[:,0]*u[0]-v[:,1]*u[1]-u[2])<=.08
   cache[k,i]=p,near,road
  p,near,road=cache[k,i];m=mask(p,tup(x))
  rows.append(dict(case=k,i=i,task=task,arm=arm,n=m.sum(),neighbor=int((near&m).any()),road=int((road&m).any()) if road is not None else None))
f=pd.DataFrame(rows)
f.to_csv('flags.csv',index=False)
print(f.groupby(['task','arm']).agg({'neighbor':['sum','size'],'road':['sum','count']}))
g=pd.read_csv('paired.csv',dtype={'case':str})
for arm in 'AB':
 h=f[f.arm==arm]
 d=g.merge(h,on=['case','i','task'])
 d['clear']=(d[arm+'_pass']==1)&(d.road==0)&(d.neighbor==0)
 print(arm,d.groupby('task').clear.sum().to_dict())
