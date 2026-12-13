"""Exploratory only, following failed initial gate. Preserve all observed points."""
from pathlib import Path
import pandas as pd,json,hashlib
d=Path(__file__).resolve().parent
p=pd.read_csv(d/'picks.csv')
f=pd.read_csv(d/'features.csv').set_index('idx')
pool=json.loads((d/'boxes.json').read_text())
src=json.loads((d.parent/'V10/reviewed_copy.json').read_text())
base={(o['case'],o['i']):[o[k] for k in ['center_xyz','size_wlh','rotation_wxyz']] for o in src}
plan=[]
for r in p.itertuples():
 x,y=f.loc[r.original],f.loc[r.best]
 if r.best==r.original or base[r.case,r.i]!=pool[r.original]:continue
 # x39 = intersection / max(n_old,n_new), x42 = n_new/n_old.
 if y.x42>=1.20 and y.x39*y.x42>=1-1e-7 and y.x50==0 and r.score>r.old_score:
  plan.append(dict(case=r.case,i=r.i,old=pool[r.original],new=pool[r.best],method=y.tag))
(d/'additive.json').write_text(json.dumps(plan))
(d/'additive.sha256').write_text(''.join(hashlib.sha256((d/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in ['additive.py','additive.json']))
