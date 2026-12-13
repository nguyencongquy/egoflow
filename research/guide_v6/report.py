import pandas as pd
from pathlib import Path
import sys
tags=sys.argv[1:] or ['0','X','Z']
def read(name):
 return pd.concat([pd.read_csv(f'{k}/{name}.csv',dtype={'case':str}).assign(cohort='QC' if k=='0' else k) for k in tags],ignore_index=True)
f=read('frames');w=read('windows');idx=read('index')
assert not idx.track.duplicated().any()
assert not f.duplicated(['case','task','l','r','i']).any()
f.to_csv('paired.csv',index=False)
w.to_csv('windows.csv',index=False)
rows=[]
for (cohort,task),g in f.groupby(['cohort','task']):
 m=g[(g.valid==1)&(g.A_emitted==1)&(g.B_emitted==1)]
 h=w[(w.cohort==cohort)&(w.task==task)]
 r=dict(cohort=cohort,task=task,N=g.valid.sum(),common=len(m),A=g.A_pass.sum(),B=g.B_pass.sum(),gain=(g.B_pass>g.A_pass).sum(),lost=(g.B_pass<g.A_pass).sum())
 for v in ('strict','emitted','center','yaw','iou'):
  for arm in 'AB':
   r[arm+v]=round(m[arm+'_'+v].mean(),4) if v not in ('emitted','strict') else g[arm+'_'+v].sum()
 if len(h):
  r.update(attempts=len(h),eligible=h.eligible.sum(),possible=h.interior.sum())
  for arm in 'AB':r[arm+'whole']=g.groupby(['case','l','r'])[arm+'_pass'].min().sum()
 rows.append(r)
x=pd.DataFrame(rows);x.to_csv('summary.csv',index=False)
print(x[['cohort','task','N','common','A','B','gain','lost','Astrict','Bstrict','Acenter','Bcenter','Ayaw','Byaw','Aiou','Biou','Awhole','Bwhole']].to_string(index=False))
