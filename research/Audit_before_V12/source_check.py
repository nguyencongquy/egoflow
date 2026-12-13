exec(open('inputs.py').read())
import pandas as pd
from v7 import surface
out=Path('../Audit_before_V12')
lookup={c['id']:c for c in cases}
pred={(x['case'],x['i']):field(x) for x in load('../V11/reviewed_copy.json')}
rows=[]
for e in pd.read_csv(out/'frames.csv').query('valid==1 and emit==1').itertuples():
 k=e.case;i=e.i;c=lookup[k];sc=ds[c['scene']];tr=c['track']
 b=sc['truth'][tr][i][0];x=pred[k,i];p=cloud(i,b);g=proxy(p,b)
 m=mask(p,x);n=mask(p,g);d=surface(p,b);a=m&~n
 v=local(p[m],x)
 own=max(np.r_[half(x)-v.max(0),half(x)+v.min(0)]) if len(v) else np.inf
 near=np.zeros(len(p),bool)
 for track,seq in sc['truth'].items():
  if track!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],b[0]))<18:near|=mask(p,seq[i][0])
 rows.append(dict(case=k,i=i,pattern=e.pattern,own=own,excess=a.sum(),extra_other=(a&near).sum(),ref_other=(n&near).sum(),low_extra=None if d is None else (a&(d<=0)).sum(),low_ref=None if d is None else (n&(d<=0)).sum(),outside=(a&~mask(p,b)).sum()))
f=pd.DataFrame(rows)
f.to_csv(out/'source_check.csv',index=False)
print(f[f.case.isin(['Z30','Z116','X2'])].groupby('case').median(numeric_only=True).to_string())
print('low ref',sum(f.low_ref>0),'eligible',f.low_ref.count(),'other ref',sum(f.ref_other>0),'own tight',sum(f.own<=.1))
