import pandas as pd
from inputs import ds
def read(n):return pd.read_csv(n+'.csv',dtype={'case':str})
f=read('paired')
q=read('objects')
f=f.merge(q[['case','scene']],on='case',validate='many_to_one')
f['log']=f.scene.map(lambda s:ds[s]['log'])
mask=f.task.isin(['P','T'])
for key in ['pass','emitted','strict','center','yaw','iou']:
 f['demo_'+key]=f['B_'+key].where(~mask,f['A_'+key])
f.to_csv('demo-paired.csv',index=False)
f['gain']=f.demo_pass-f.A_pass
g=f.groupby(['task','log']).gain.sum().unstack(fill_value=0)
g.to_csv('log-deltas.csv')
print(g.loc[['I','L','noise']].to_numpy())
for t in ['I','L','noise']:
 x=f[(f.task==t)&(f.valid==1)]
 y=x.groupby('case').gain.sum()
 print(t,'objects improved/same/worse',sum(y>0),sum(y==0),sum(y<0))
print('changes from failed anchors >2m',sum((f.task=='gross')&((f.A_center-f.B_center).abs()>1e-5)))
