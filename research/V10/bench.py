import pandas as pd,numpy as np
from pathlib import Path
d=Path(__file__).resolve().parent
key=['case','i']
v=pd.read_csv(d.parent/'V9_cluster/qc188.csv')[key+['decision','after_ok','brake','turn']]
p=pd.read_csv(d/'picks.csv')
a=pd.read_csv(d/'answers.csv').set_index('idx')
f=pd.read_csv(d/'features.csv').join(a,on='idx')
z=p.join(a,on='original').join(a[['ok','iou','err','angle']],on='best',rsuffix='_new').merge(v,on=key,how='left')
z=z.merge(f.groupby(key).ok.max().rename('possible').reset_index(),on=key)
z['diag']=np.select([z.ok==1,z.purity<.5,z.recall<.5,(z.recall<.90)&(z.purity<.90),z.recall<.90,z.purity<.90,z.angle>5,z.err>.3,z.iou<.7,z.gap>.1],['pass','mostly_other','mostly_missing','mixed','missing','extra','heading','center','extent','gap'],'n/a')
for k in ['guard','queue']:z[k+'_ok']=np.where(z[k]==1,z.ok_new,z.ok)
t=z[z.decision.notna()]
h=t[t.decision=='no_passing_candidate']
assert len(t)==188 and len(h)==89 and t.ok.sum()==46
print('all emitted',len(z),'valid',z.ok.count())
for name,w in [('all',z.dropna(subset=['ok'])),('188',t),('89',h),('V9 protected',t[t.after_ok==1]),('non-target',z[z.decision.isna()].dropna(subset=['ok']))]:
 print(name,len(w),'possible',w.possible.sum(),'before',w.ok.sum())
 for k in ['ok_new','guard_ok','queue_ok']:
  print(k,w[k].sum(),'changes',sum(w.best!=w.original) if k=='ok_new' else w[k[:-3]].sum(),'rescues',(w[k]>w.ok).sum(),'lost',(w[k]<w.ok).sum())
print(h.diag.value_counts())
print(h[h.possible==1][key+['diag','score','ok_new','guard','queue']].round(3).to_string(index=False))
print('invalid',z[z.ok.isna()][['guard','queue']].sum())
z.to_csv(d/'benchmark.csv',index=False);h.to_csv(d/'diagnosis89.csv',index=False)
