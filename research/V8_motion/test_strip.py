exec(open('inputs.py').read())
import pandas as pd,sys
from pathlib import Path
dest=Path('../V8_motion');sys.path.insert(0,str(dest.resolve()))
from strip import strips
f=pd.read_csv(dest/'frames.csv')
lookup={c['id']:c for c in cases}
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
drafts={(k,i):tup(x) for k,i,x in load(dest/'drafts.json')}
rows=[];traces=[]
for k,d in f.groupby('case'):
 c=lookup[k];tr=c['track'];cat=c['cat'];sc=ds[c['scene']]
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0])
 def ref(i):return proxy(raw(i)[0],sc['truth'][tr][i][0])
 a,b=ref(l),ref(r)
 times=np.array([clock(i)-clock(l) for i in range(l,r+1)])
 ts=times/times[-1]
 def read(j,o,radius):
  p,tree=raw(l+j);return p[sorted(tree.query_ball_point(o[:2],radius))]
 states=strips(a,b,ts,cat,read)
 G={i:ref(i) for i in range(l+1,r)}
 P={i:cloud(i,z) for i,z in G.items() if z}
 for e in d.itertuples():
  i=e.i;j=i-l;x=pred.get((k,i));old=drafts.get((k,i));z,one,options=states[j] if states else (None,None,[])
  # Only full spans for large vehicle proposals. Never overwrite existing V7 outputs.
  def acceptable(cand):
   if cand is None:return False
   w,lenx,h=cand[1]
   if 'bus' in cat:return lenx>=8 and w>=1.7 and h>=1.9
   if 'truck' in cat:return lenx>=1.4 and w>=1.7 and h>=1.2
   return w>=1.25 and lenx>=2.4 and h>=.85
  y=x or next((v for v in (z,old) if acceptable(v)),None)
  row=dict(case=k,i=i,strip=int(bool(states)),beststrip=max([0]+[evaluate(i,v)[0] for v in options if v]),single=evaluate(i,x or one)[0],both=evaluate(i,x or z)[0],after=evaluate(i,y)[0],strict=evaluate(i,y)[1],added=int(not x and bool(y)))
  if not x and y:
   traces.append([k,i,y]);p=cloud(i,y);m=mask(p,y)
   row['other_count']=max([0]+[(m&mask(p,seq[i][0])).sum() for t,seq in sc['truth'].items() if t!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],y[0]))<15])
   row['count']=m.sum()
  rows.append(row)
 print(k,flush=True)
dump(dest/'second.json',traces)
u=f.merge(pd.DataFrame(rows),on=['case','i'],validate='one_to_one')
u.to_csv(dest/'second.csv',index=False)
