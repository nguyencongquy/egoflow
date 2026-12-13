exec(open('inputs.py').read())
from temporal import model,bank,evidence
from features import trajectory,describe
import json,pandas as pd
out=Path('../V11')
old={(k,i):tup(z) for part in 'XZ' for k,t,l,r,i,arm,z in load(part+'/boxes.json') if arm=='B' and t=='L'}
lookup={c['id']:c for c in cases}
rows=[];boxes=[];shapes={}
for k,d in pd.read_csv('paired.csv').query('task=="L"').groupby('case'):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']]
 if not cat.startswith('vehicle'):continue
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0])
 obs={i:old[k,i] for i in d.i if (k,i) in old}
 for i in [l,r]:obs[i]=proxy(raw(i)[0],sc['truth'][c['track']][i][0])
 ts=np.array([clock(i) for i in range(r+1)])
 state=trajectory(obs,ts,cat)
 def read(i,x):return cloud(i,x),np.array(sc['frames'][i]['ego']['translation'])
 data,trees,h,vox=model(obs,ts,cat,read)
 shapes[k]=vox
 for i in sorted(set(obs)-{l,r}):
  x=obs[i];p,ego=read(i,x)
  adj=[obs[max(j for j in obs if j<i)],obs[min(j for j in obs if j>i)]]
  pool=[('old',x)]+list(bank(i,x,data,trees,h))
  keep=(abs(p-x[0])<=np.max([abs(np.subtract(y[0],x[0]))+np.linalg.norm(half(y)) for _,y in pool],axis=0)+.5).all(1)
  for tag,y,v in describe(p[keep],x,state[i],adj,ego,pool):
   rows.append([k,i,sc['log'],tag,len(boxes),*v,*evidence(i,y,data,trees)]);boxes.append(y)
 print(k,len(boxes),flush=True)
pd.DataFrame(rows,columns=['case','i','log','tag','idx']+['x'+str(i) for i in range(len(v)+9)]).to_csv(out/'features.csv',index=False)
(out/'boxes.json').write_text(json.dumps(boxes,default=float))
np.savez_compressed(out/'shapes.npz',**shapes)
