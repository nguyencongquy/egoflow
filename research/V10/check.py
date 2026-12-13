exec(open('inputs.py').read())
import pandas as pd,json
d=Path('../V10')
src=load('../V9_cluster/offline_long.json')
prev={(o['case'],o['i']):field(o) for o in src}
edits={(e['case'],e['i']):e for e in load(d/'dry_run.json')}
lookup={c['id']:c for c in cases}
rows=[];patch=[]
for k,df in pd.read_csv('paired.csv').query('task=="L"').groupby('case'):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']]
 G={i:proxy(raw(i)[0],sc['truth'][c['track']][i][0]) for i in df.i}
 P={i:cloud(i,g) for i,g in G.items() if g}
 for i in df.i:
  x=prev.get((k,i));e=edits.get((k,i));y=tup(e['new']) if e else x
  if e:assert tup(e['old'])==x and G[i]
  b=evaluate(i,x);a=evaluate(i,y)
  assert a[0]>=b[0]
  if a[0]>b[0]:patch.append(e)
  rows.append(dict(case=k,i=i,valid=int(G[i]!=None),proposal=e['method'] if e else '',before=b[0],after=a[0],xyz=b[2],xyz_new=a[2],yaw=b[3],yaw_new=a[3],iou=b[4],iou_new=a[4]))
f=pd.DataFrame(rows)
f.to_csv(d/'full.csv',index=False)
print('proposed',len(edits),'rescued',len(patch),'changed pass to pass',sum((f.proposal!='')&(f.before==1)))
print(f[['valid','before','after']].sum(),f.groupby('case')[['before','after']].min().sum())
z=f.merge(pd.read_csv('../V9_cluster/qc188.csv')[['case','i','decision','brake','turn','after_ok']])
assert (z.before==z.after_ok).all()
print(z[z.proposal!=''][['case','i','decision','before','after','xyz','xyz_new','yaw','yaw_new','iou','iou_new']].round(3).to_string(index=False))
print(z.groupby('decision')[['before','after']].sum())
print(z.groupby(['brake','turn'])[['before','after']].sum())
# Reference-audited copy only. Do not retain pass-to-pass edits.
changes={(e['case'],e['i']):e for e in patch}
for o in src:
 e=changes.get((o['case'],o['i']))
 if e:o.update(dict(zip(['center_xyz','size_wlh','rotation_wxyz'],e['new'])))
(d/'reviewed_copy.json').write_text(json.dumps(src))
final={(o['case'],o['i']):field(o) for o in load(d/'reviewed_copy.json')}
assert prev.keys()==final.keys() and {k for k in prev if prev[k]!=final[k]}==set(changes)
assert all(prev[r.case,r.i]==final[r.case,r.i] for r in f[f.before==1].itertuples())
print('unchanged geometry',sum(f.before))
