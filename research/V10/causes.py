"""Counterfactual scoring only. Never feed these fields into tracking."""
exec(open('inputs.py').read())
import pandas as pd
from policy import enclosing
d=Path('../V10')
xs=load(d/'boxes.json')
f=pd.read_csv(d/'diagnosis89.csv')
lookup={c['id']:c for c in cases}
r=[]
for e in f.itertuples():
 k=e.case;i=e.i;sc=ds[lookup[k]['scene']];tr=lookup[k]['track'];cat=lookup[k]['cat']
 x=tup(xs[e.original]);g=proxy(raw(i)[0],sc['truth'][tr][i][0]);p=cloud(i,g)
 G={i:g};P={i:p};m=mask(p,x);n=mask(p,g)
 def fit(sel,b):return evaluate(i,enclosing(p[sel],b))[0]
 q=local(p[n],x)
 lo=q.min(0);hi=q.max(0)
 axis=np.maximum(abs(lo+half(x)),abs(hi-half(x)))
 vals=dict(case=k,i=i,main_axis='LWH'[axis.argmax()],longitudinal=axis[0],lateral=axis[1],vertical=axis[2],
           add_only=fit(m|n,x),remove_only=fit(m&n,x),membership_only=fit(n,x),orientation_only=fit(m,g),both=fit(n,g))
 r.append(vals)
b=f.merge(pd.DataFrame(r));b.to_csv(d/'counterfactual.csv',index=False)
print(b.main_axis.value_counts())
print(b[['add_only','remove_only','membership_only','orientation_only','both']].sum())
print('runs',sum((i-1) not in set(g.i) for k,g in b.groupby('case') for i in g.i))
print('in runs',sum((i-1) in set(g.i) or (i+1) in set(g.i) for k,g in b.groupby('case') for i in g.i))
