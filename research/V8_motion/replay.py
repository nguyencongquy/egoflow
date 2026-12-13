exec(open('inputs.py').read())
import pandas as pd,sys
from pathlib import Path
dest=Path('../V8_motion');sys.path.insert(0,str(dest.resolve()))
from conservative import select
from motion import ground
f=pd.read_csv(dest/'second.csv')
lookup={c['id']:c for c in cases}
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
drafts={(k,i):tup(x) for k,i,x in load(dest/'second.json')}
rows=[]
for k,d in f.groupby('case'):
 c=lookup[k];tr=c['track'];cat=c['cat'];sc=ds[c['scene']]
 old={i:pred[k,i] for i in d.i if (k,i) in pred}
 out=select(old,{i:drafts[k,i] for i in d.i if (k,i) in drafts},cloud,cat)
 assert all(out[i] is old[i] for i in old)
 for e in d.itertuples():
  i=e.i;x=out.get(i)
  row=dict(case=k,i=i,release=e.base,extra=0,road=None)
  if i not in old and x:
   b=sc['truth'][tr][i][0];g=proxy(raw(i)[0],b);p=cloud(i,b);G={i:g};P={i:p}
   m=mask(p,x);v=p-np.array(b[0]);v[:,2]=p[:,2];u=ground(v,b[0][2]-.25*b[1][2])
   row.update(release=evaluate(i,x)[0],extra=1,road=int((m&(abs(v[:,2]-v[:,0]*u[0]-v[:,1]*u[1]-u[2])<=.08)).sum()) if u is not None else None)
  rows.append(row)
u=f.merge(pd.DataFrame(rows),on=['case','i'])
u.to_csv(dest/'audit.csv',index=False)
print(u.query('extra==1')[['case','i','valid','release','road','other_count','count']])
m=u[u.vehicle&u.moving]
for name,d in [('all',u),('moving',m),('brake',m[m.brake]),('turn',m[m.turn]),('both',m[m.turn&m.brake])]:
 print(name,len(d),int(d.valid.sum()),d[['base','release','extra']].sum().tolist(),'unscored',sum((d.valid==0)&(d.extra==1)),'whole',d.groupby('case').release.min().sum())
