exec(open('inputs.py').read())
exec(open('../V8_research/guarded.py').read())
import pandas as pd
from pathlib import Path
dest=Path('../V8_research')
f=pd.read_csv('paired.csv',dtype={'case':str}).query("task in ['I','L','Inoise']")
lookup={c['id']:c for c in cases}
pred={(k,t,i):tup(x) for d in '0XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t in ('I','L','Inoise')}
rows=[];flags=[]
from motion import ground
for (k,t,l,r),d in f.groupby(['case','task','l','r']):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 def ref(i):
  if k[0]=='0':
   v=labels[k].get(str(i));return field(v) if v and v.get('center_xyz') else None
  return proxy(raw(i)[0],sc['truth'][tr][i][0])
 a,b=ref(l),ref(r)
 if t=='Inoise':a,b=noise(a,tr,l),noise(b,tr,r)
 seeds=stable(a,b,cloud(l,a),cloud(r,b),cat)
 for e in d.itertuples():
  i=e.i;x=pred.get((k,t,i))
  y=guarded(a,b,seeds,cloud(i,a),x) if seeds is not None else x
  score=e.B_pass
  if y is not x:
   G={i:ref(i)};P={i:cloud(i,G[i])} if G[i] else {}
   assert evaluate(i,x)[0]==e.B_pass
   score=evaluate(i,y)[0]
   b0=sc['truth'][tr][i][0];p=cloud(i,b0)
   v=p-np.array(b0[0]);v[:,2]=p[:,2]
   u=ground(v,b0[0][2]-.25*b0[1][2])
   near=np.zeros(len(p),bool)
   for other,seq in sc['truth'].items():
    if tr!=other and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],b0[0]))<18:near|=mask(p,seq[i][0])
   for what,z in [('before',x),('after',y)]:
    m=mask(p,z)
    flags.append(dict(case=k,task=t,i=i,arm=what,neighbor=int((m&near).sum()),ground=int((m&(abs(v[:,2]-v[:,0]*u[0]-v[:,1]*u[1]-u[2])<=.08)).sum()) if u is not None else None))
  rows.append(dict(case=k,task=t,l=l,r=r,i=i,cohort=e.cohort,scene=c['scene'],log=sc['log'],valid=e.valid,gate=int(seeds is not None),changed=int(y is not x),base=e.B_pass,after=score))
u=pd.DataFrame(flags);u.to_csv(dest/'flags.csv',index=False)
print(u.query("task=='L'").groupby(['case','arm'])[['neighbor','ground']].sum())