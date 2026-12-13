exec(open('inputs.py').read())
import pandas as pd,json,sys
from features import trajectory,proposals,describe
out=Path('../V10')
v9={(k,i):[('graph',tup(y)) for spec,y in bank] for k,i,bank in load('../V9_cluster/bank.json')}
old={(k,i):tup(z) for part in 'XZ' for k,t,l,r,i,arm,z in load(part+'/boxes.json') if arm=='B' and t=='L'}
lookup={c['id']:c for c in cases}
rows=[];boxes=[]
for k,d in pd.read_csv('paired.csv').query('task=="L"').groupby('case'):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']]
 if not cat.startswith('vehicle'):continue
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0])
 obs={i:old[k,i] for i in d.i if (k,i) in old}
 for i in [l,r]:obs[i]=proxy(raw(i)[0],sc['truth'][c['track']][i][0])
 ts=np.array([clock(i) for i in range(r+1)])
 state=trajectory(obs,ts,cat)
 for i in sorted(set(obs)-{l,r}):
  x=obs[i];p=cloud(i,x);ego=np.array(sc['frames'][i]['ego']['translation'])
  adj=[obs[max(j for j in obs if j<i)],obs[min(j for j in obs if j>i)]]
  pool=list(proposals(p,ego,x,state[i],adj,v9.get((k,i),[])))
  keep=(abs(p-x[0])<=np.max([abs(np.subtract(y[0],x[0]))+np.linalg.norm(half(y)) for _,y in pool],axis=0)+.5).all(1)
  for tag,y,v in describe(p[keep],x,state[i],adj,ego,pool):
   rows.append([k,i,sc['log'],tag,len(boxes),*v]);boxes.append(y)
 print(k,len(boxes),flush=True)
pd.DataFrame(rows,columns=['case','i','log','tag','idx']+['x'+str(i) for i in range(len(v))]).to_csv(out/'features.csv',index=False)
(out/'boxes.json').write_text(json.dumps(boxes,default=float))
