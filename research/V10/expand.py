"""Exploratory expansion test. Only geometric evidence and frozen predictions."""
exec(open('inputs.py').read())
import pandas as pd,json,hashlib
d=Path('../V10')
picks=pd.read_csv(d/'picks.csv')
pool=load(d/'boxes.json')
lookup={c['id']:c for c in cases}
from v7 import surface
rows=[]
for e in picks.itertuples():
 k=e.case;i=e.i;c=lookup[k];sc=ds[c['scene']]
 x,y=tup(pool[e.original]),tup(pool[e.best])
 p=cloud(i,x)
 a,b=mask(p,x),mask(p,y)
 shared=(a&b).sum()/max(a.sum(),1)
 gain=b.sum()/max(a.sum(),1)
 h=surface(p,x)
 clean=h is not None and (h[b]>0).all()
 expand=bool(shared>=.98 and gain>=1.20 and clean and e.score>e.old_score and delta(x,y)[1]<=5)
 rows.append(dict(case=k,i=i,shared=shared,ratio=gain,clean=clean,expand=expand))
pd.DataFrame(rows).to_csv(d/'expand.csv',index=False)
