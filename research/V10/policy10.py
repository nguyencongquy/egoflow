"""Exploratory screen, no answer file input. Only propose changes to original, untouched drafts."""
exec(open('inputs.py').read())
import pandas as pd,json,hashlib
d=Path('../V10')
p=pd.read_csv(d/'picks.csv').merge(pd.read_csv(d/'expand.csv'))
pool=load(d/'boxes.json')
tags=pd.read_csv(d/'features.csv',usecols=['idx','tag']).set_index('idx').tag
lookup={c['id']:c for c in cases}
bounds=pd.read_csv('paired.csv',usecols=['case','task','l','r']).query('task=="L"').groupby('case').first()
plans=[]
for k,g in p.groupby('case'):
 c=lookup[k];sc=ds[c['scene']]
 a,b=[proxy(raw(j)[0],sc['truth'][c['track']][j][0]) for j in [bounds.loc[k,'l'],bounds.loc[k,'r']]]
 bend=delta(a,b)[1]>30
 for e in g.itertuples():
  if e.original==e.best:continue
  # On turns allow yaw-only refinements if the observed points are preserved.
  angle=bend and e.clean and e.shared>=.98 and .98<=e.ratio<=1.02 and tags[e.best]=='angle'
  if angle or e.expand or e.guard:
   plans.append(dict(case=k,i=int(e.i),original=int(e.original),best=int(e.best),method='turn' if angle else 'expand' if e.expand else 'guard'))
pd.DataFrame(plans).to_csv(d/'proposed.csv',index=False)
