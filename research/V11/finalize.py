from pathlib import Path
import pandas as pd,json,numpy as np
d=Path(__file__).resolve().parent
rows=json.loads((d.parent/'V10/reviewed_copy.json').read_text())
f=pd.read_csv(d/'full.csv').rename(columns={'after':'rejected_qc','dry':'rejected_raw','proposal':'rejected_proposal'})
plan={(r['case'],r['i']):r for r in json.loads((d/'additive.json').read_text())}
f['proposed']=[(r.case,r.i) in plan for r in f.itertuples()]
f['after']=np.where(f.proposed,f.top,f.before)
assert (f.after>=f.before).all() and not len(f[f.proposed&(f.before==1)])
changes={(r.case,r.i) for r in f.itertuples() if r.after>r.before}
for o in rows:
 key=o['case'],o['i']
 if key in changes:
  o.update(dict(zip(['center_xyz','size_wlh','rotation_wxyz'],plan[key]['new'])))
(d/'reviewed_copy.json').write_text(json.dumps(rows))
base=json.loads((d.parent/'V10/reviewed_copy.json').read_text())
check=json.loads((d/'reviewed_copy.json').read_text())
assert len(base)==len(check) and {(o['case'],o['i']) for o,p in zip(base,check) if o!=p}==changes
print('exactly changed',len(changes),'protected',f.before.sum(),'whole',f.groupby('case').after.min().sum())
f.to_csv(d/'before_after.csv',index=False)
for tag,g in [('all',f),('188',f[f.group188]),('89',f[f.group89]),('74',f[f.hard74])]:
 z=g[g.old_L.notna()]
 b=z[['old_L','old_R']].max(axis=1)
 a=z[['new_L','new_R']].max(axis=1)
 print(tag,'proposed',g.proposed.sum(),'strict',g.before.sum(),g.after.sum(),'ends within 30cm',sum(b<=.30),sum(np.where(z.after>z.before,a,b)<=.30),'worse dry IoU',sum(z.proposed&(z.new_iou<z.old_iou)))
q=f.merge(pd.read_csv(d.parent/'V9_cluster/qc188.csv')[['case','i','brake','turn']])
print(q.groupby(['brake','turn'])[['before','after']].sum())
