exec(open('inputs.py').read())
import json,pandas as pd
d=Path('../V11')
src=load('../V10/reviewed_copy.json')
prev={(o['case'],o['i']):field(o) for o in src}
plans={(o['case'],o['i']):o for o in load(d/'dry_run.json')}
lookup={c['id']:c for c in cases}
boxes=load(d/'boxes.json')
cand=pd.read_csv(d/'ranked.csv').merge(pd.read_csv(d/'answers.csv'),on='idx',how='left')
groups=dict(tuple(cand.groupby(['case','i'])))
top=pd.read_csv(d/'picks.csv').set_index(['case','i'])
old89=pd.read_csv('../V10/counterfactual.csv').set_index(['case','i'])
old188=pd.read_csv('../V9_cluster/qc188.csv').set_index(['case','i'])
def ends(x,g):
 # Coordinates of the two longitudinal face centers in reference frame
 q=local(np.array(x[0])[None,:],g)[0,0]
 span=half(x)[0]*rot(x[2])[:,0].dot(rot(g[2])[:,0])
 return abs(q-span+half(g)[0]),abs(q+span-half(g)[0])
rows=[];changes={}
for k,df in pd.read_csv('paired.csv').query('task=="L"').groupby('case'):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']]
 G={i:proxy(raw(i)[0],sc['truth'][c['track']][i][0]) for i in df.i}
 P={i:cloud(i,g) for i,g in G.items() if g}
 for i in df.i:
  key=k,i;x=prev.get(key);g=G[i];b=evaluate(i,x)
  row=dict(case=k,i=i,valid=int(g is not None),before=b[0],after=b[0],dry=b[0],group89=key in old89.index,group188=key in old188.index,
    hard74=key in old89.index and old89.loc[key,'possible']==0,proposal=key in plans)
  rows.append(row)
  if not g or key not in groups:continue
  group=groups[key];rank=top.loc[key];y=tup(boxes[int(rank.best)])
  a=evaluate(i,y)
  assert a[0]==group[group.idx==rank.best].ok.iloc[0]
  row.update(original=int(group[group.tag=='old'].ok.iloc[0]),top=a[0],possible=int(group.ok.max()),count=len(group),
   best=int(rank.best),score=rank.score,old_L=ends(x,g)[0],old_R=ends(x,g)[1],new_L=ends(y,g)[0],new_R=ends(y,g)[1],
   old_iou=b[4],new_iou=a[4],old_yaw=b[3],new_yaw=a[3],old_center=b[2],new_center=a[2])
  if key in plans:
   assert tup(plans[key]['old'])==x and tup(plans[key]['new'])==y
   row.update(dry=a[0])
   if a[0]>b[0]:
    row['after']=1;changes[key]=y
f=pd.DataFrame(rows)
v10=pd.read_csv('../V10/full.csv')
assert (f.merge(v10,on=['case','i'],suffixes=['','_10']).eval('before == after_10')).all()
f.to_csv(d/'full.csv',index=False)
print('plan count',len(plans),'audited changes',len(changes))
for name,part in [('overall',f),('188',f[f.group188]),('89',f[f.group89]),('74',f[f.hard74])]:
 z=part.dropna(subset=['top'])
 print(name,len(part),len(z),'QC',part.before.sum(),part.after.sum(),'blind raw orig, top, possible',z.original.sum(),z.top.sum(),z.possible.sum(),'top harms',sum(z.top<z.original))
 print('proposed',part.proposal.sum(),'dry harm',sum(part.dry<part.before),'pass to pass',sum(part.proposal&(part.before==1)&(part.dry==1)))
 for which in ['old','new']:
  err=z[[which+'_L',which+'_R']].max(axis=1)
  print(which,'max end error median',round(err.median(),4),'both<=.30',sum(err<=.30))
print('whole',f.groupby('case')[['before','after']].min().sum())
print(f[f.group89&(f.possible==1)][['case','i','before','top','proposal','after','old_iou','new_iou']].round(3).to_string(index=False))
for o in src:
 if (o['case'],o['i']) in changes:o.update(dict(zip(['center_xyz','size_wlh','rotation_wxyz'],changes[o['case'],o['i']])))
(d/'reviewed_copy.json').write_text(json.dumps(src))
final={(o['case'],o['i']):field(o) for o in load(d/'reviewed_copy.json')}
assert final.keys()==prev.keys() and {key for key in prev if prev[key]!=final[key]}==set(changes)
assert all(prev[r.case,r.i]==final[r.case,r.i] for r in f[f.before==1].itertuples())
print('protected',sum(f.before))
