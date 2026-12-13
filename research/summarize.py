import pandas as pd,json,numpy as np
from io_data import *
d=pd.read_csv('results/frames.csv')
other=pd.read_csv('check/frames.csv')
assert d.drop(columns='ms').equals(other.drop(columns='ms'))
assert np.isfinite(d.loc[d.required==1,['xy','xyz','yaw','iou','bottom','dim']]).all().all()
g=load('manifests/pairsgroups.json')
d['absZ']=d.bottom.abs()
d['update']=d['info'].map(lambda x:json.loads(x).get('reason')=='update')
d['plane']=d['info'].map(lambda x:json.loads(x).get('ground')=='plane')
ix=['group','id','seed','task','arm']
r=d.groupby(ix).agg(N=('strict','size'),req=('required','sum'),hits=('strict','sum'),all_ok=('strict','min'),min_iou=('iou','min'),worst_xyz=('xyz','max'),max_deg=('yaw','max'),max_z=('absZ','max'),updates=('update','sum')).reset_index()
r.to_csv('results/tracks.csv',index=False)
print(r.query("group=='new' and seed=='clean' and arm in ['A','B']").round(3).to_string(index=False))
d['cohort']=d.apply(lambda x:next((n for n in ['observable','near_static'] if n in g.get(x.id,[])),x.group),axis=1)
stats=[]
for keys,x in d.groupby(['cohort','arm','task','seed']):
 row=dict(zip(['cohort','arm','task','seed'],keys));row.update(n=len(x),valid=x.required.sum(),hits=x.strict.sum(),empty=(x.pts==0).sum(),rival2m=(x.nearby_vehicle>0).sum(),updated=x['update'].sum(),plane=x.plane.sum())
 for k in ['xyz','xy','iou','yaw','absZ','bottom','dim','ms']:
  row[k+'_mean']=x[k].mean();row[k+'_p95']=x[k].quantile(.95);row[k+'_median']=x[k].median()
 stats.append(row)
pd.DataFrame(stats).to_csv('results/metrics.csv',index=False)
q=d[d.arm.isin(['A','B','BZ'])].pivot(index=['cohort','id','seed','frame','log','track'],columns='arm',values='strict').reset_index()
rows=[]
for (name,seed),x in q.groupby(['cohort','seed']):
 for m in ['B','BZ']:
  good=x[m]>x.A;bad=x[m]<x.A
  logs=x.groupby('log')[[m,'A']].sum();rng=np.random.default_rng(20261213)
  arr=(logs[m]-logs.A).values;ns=x.groupby('log').size().values
  j=rng.integers(len(arr),size=(3000,len(arr)))
  ci=np.quantile(100*arr[j].sum(axis=1)/ns[j].sum(axis=1),[.025,.975]) if len(arr)>=4 else [None,None]
  rows.append(dict(name=name,seed=seed,arm=m,n=len(x),A=x.A.sum(),B=x[m].sum(),rescued=good.sum(),damaged=bad.sum(),tracks_damaged=x[bad].track.nunique(),logs=len(arr),lo=ci[0],hi=ci[1]))
pd.DataFrame(rows).to_csv('results/paired.csv',index=False)
rows=[]
for (group,arm,task),x in d.query("group in ['cold_controls','historical50']").groupby(['group','arm','task']):
 for h in [1,4,8,10,16]:
  y=x[x.frame<=x.a+h];p=y.groupby('id').strict.agg(['size','min']);z=y[y.frame==y.a+h]
  rows.append(dict(group=group,arm=arm,task=task,h=h,n=len(p),complete=((p['size']==h)&(p['min']==1)).sum(),eligible=z.required.sum(),point=z.strict.sum()))
pd.DataFrame(rows).to_csv('results/prefix.csv',index=False)
