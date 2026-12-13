import pandas as pd, numpy as np
f=pd.read_csv('../V7_research/diagnostics.csv',dtype={'case':str})
m=f[(f.anchor==0)&(f.valid==1)].copy()
m['change']=m.midpass-m.base
print('mid',m.groupby('case').change.sum().value_counts().sort_index().to_dict(),len(m),sum(m.change>0),sum(m.change<0))
print('by log',m.groupby('log').change.sum().to_list())
d=f[(f.task=='L')&(f.valid==1)&(f.strict==1)&(f.base==0)]
print('strict misses coverage purity tight', (d[['coverage','purity','tight']]==0).sum().to_dict())
g=pd.read_csv('paired.csv',dtype={'case':str}).merge(f[['case','task','i','log']],on=['case','task','i'])
for t,h in g[g.valid==1].groupby('task'):
 h=h.copy();h['diff']=h.B_pass-h.A_pass; print(t,'paired gain by log',h.groupby('log')['diff'].sum().tolist())
 if t=='P':
  print('P mean/median/90',h[['A_center','B_center']].quantile([.5,.9]),'wins losses',sum(h.A_center>h.B_center+1e-6),sum(h.A_center<h.B_center-1e-6))
  print('P log means',(h.A_center-h.B_center).groupby(h.log).mean().round(3).tolist())
