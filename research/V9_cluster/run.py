exec(open('inputs.py').read())
from cluster9 import generate
import pandas as pd,json
dest=Path('../V9_cluster')
v8=Path('../V8_quality')
f=pd.read_csv('paired.csv').query('task=="L"')
q=pd.read_csv(v8/'qc188.csv')
old={(k,i):tup(z) for part in 'XZ' for k,t,l,r,i,arm,z in load(part+'/boxes.json') if arm=='B' and t=='L'}
lookup={c['id']:c for c in cases}
rows=[]
for k,d in f[f.case.isin(q.case)].groupby('case'):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 l=int(d.l.iloc[0]);r=int(d.r.iloc[0])
 a,b=[proxy(raw(i)[0],sc['truth'][tr][i][0]) for i in [l,r]]
 for i in sorted(d.i):
  if (k,i) not in old:continue
  x=old[k,i];t=(clock(i)-clock(l))/(clock(r)-clock(l))
  adj=[old.get((k,i-1),a if i==l+1 else None),old.get((k,i+1),b if i==r-1 else None)]
  center=np.mean([z[0] for z in adj],axis=0) if all(adj) else None
  p=cloud(i,x)
  ego=np.array(sc['frames'][i]['ego']['translation'])
  bank=list(generate(p,ego,x,a,b,t,center))
  rows.append([k,int(i),bank])
 print(k,len(rows),sum(len(h) for _,_,h in rows),flush=True)
(dest/'bank.json').write_text(json.dumps(rows,default=float))
