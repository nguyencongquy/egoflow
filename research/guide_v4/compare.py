import pandas as pd
from pathlib import Path
import json
A=Path('../guide_v3/verified')
def read(p):return pd.read_csv(p,dtype={'case':str})
rows=[];raw=[]
for tag,path in [('A',A),('B',Path('.'))]:
 s=read(path/'segments.csv')
 f=read(path/'fits.csv')
 d=read(path/'decisions.csv')
 for external in (False,True):
  cohort='52' if external else 'QC'
  b=s[s.case.str.startswith('X')==external]
  x=f[f.case.str.startswith('X')==external]
  for mode,g in x.groupby('mode'):
   raw.append(dict(arm=tag,cohort=cohort,mode=mode,total=len(g),proposed=(g.why=='Xem bản fit').sum(),before=g.before.sum(),after=g.after.sum(),lost=(g.before*(1-g.after)).sum(),center=g.xyz1.mean(),yaw=g.yaw1.mean()))
  for (mode,policy),g in b[b.policy.isin(['adaptive','oldgap','fixed4','fixed8'])].groupby(['mode','policy']):
   rows.append(dict(arm=tag,cohort=cohort,mode=mode,policy=policy,starts=len(g),stop=(g.gap==0).sum(),single=(g.gap==1).sum(),selected=(g.gap>=2).sum(),total=g.total.sum(),good=g.good.sum(),usable=g.usable.sum(),errors=g.errors.sum(),complete=g.complete.sum(),both=(g.complete*g.anchor_ok).sum()))
  if not external: continue
  h=b[b['mode']=='clean']
  m=h[h.policy=='adaptive']
  for v in ['usable','complete']:
   matrix=h[h.policy.str.isnumeric()].pivot(index='case',columns='gap',values=v)
   print(tag,v,m[v].sum(),'matched',matrix[m.gap.tolist()].mean(axis=1).sum())
 direct=read('direct.csv')
 q=direct[(direct.arm==tag)&direct.case.str.startswith('X')]
 assert q.passed.sum()==s[(s['mode']=='clean')&s.case.str.startswith('X')&(s.policy=='fixed8')].good.sum()
 assert (read('tracking.csv').query('arm==@tag').emitted.sum()==d[d['mode']=='clean'].gap.sum())
for name,x in [('fit_ab',raw),('guide_ab',rows)]:
 y=pd.DataFrame(x)
 y.to_csv(name+'.csv',index=False)
 print((y if name=='fit_ab' else y[(y['mode']=='clean')|((y.policy=='adaptive')&(y['mode']=='noiseFit'))]).round(3).to_string(index=False))
