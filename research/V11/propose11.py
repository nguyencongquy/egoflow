"""Non-destructive suggestion list. No interior answers loaded here."""
from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
d=Path(__file__).resolve().parent
p=pd.read_csv(d/'picks.csv')
f=pd.read_csv(d/'features.csv').set_index('idx')
pool=json.loads((d/'boxes.json').read_text())
votes=[]
for r in p.itertuples():
 x,y=f.loc[r.original],f.loc[r.best]
 if r.best==r.original:continue
 # Prefer new returns at either longitudinal face supported in neighboring scans.
 grounded=y.x50==0
 supported=y.x47<=.3 and min(y.x48,y.x49)>=.5
 moved=max(abs(y.x51-x.x51),abs(y.x52-x.x52))
 if grounded and supported and moved>=.12 and r.score>=.25 and r.score-r.old_score>=.12:
  method='ends'
 elif r.guard and grounded:method='guard'
 else:continue
 votes.append([r.case,r.i,r.original,r.best,method])
pd.DataFrame(votes,columns=['case','i','original','best','method']).to_csv(d/'proposed.csv',index=False)
