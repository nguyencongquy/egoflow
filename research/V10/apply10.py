"""Dry run, require exact match to source geometry. No scores or annotations."""
from pathlib import Path
import json,pandas as pd,hashlib
d=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text())
source=load(d.parent/'V9_cluster/offline_long.json')
xs=load(d/'boxes.json')
fields=['center_xyz','size_wlh','rotation_wxyz']
records={(o['case'],o['i']):o for o in source}
plan=[]
for e in pd.read_csv(d/'proposed.csv').itertuples():
 o=records[e.case,e.i]
 if [o[x] for x in fields]!=xs[e.original]:continue
 plan.append(dict(case=e.case,i=e.i,method=e.method,old=xs[e.original],new=xs[e.best]))
(d/'dry_run.json').write_text(json.dumps(plan))
(d/'frozen_policy.txt').write_text(''.join(hashlib.sha256((d/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in ['expand.py','policy10.py','apply10.py','proposed.csv','dry_run.json']))
