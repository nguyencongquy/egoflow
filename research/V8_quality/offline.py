"""Reference-assisted QC copy, never a prediction or an unbiased performance test."""
exec(open('inputs.py').read())
import pandas as pd,json,hashlib
from motion import ground
dest=Path('../V8_quality')
read=lambda name:pd.read_csv(dest/name,dtype={'case':str})
target=read('target.csv')
pool=read('quality.csv')
lookup={c['id']:c for c in cases}
boxes={(k,t,i,tag):tup(z) for g in '0XZ' for k,t,i,tag,z in load(dest/(g+'.json'))}
truth=load('X/boxes.json')+load('Z/boxes.json')
base={(k,i):tup(z) for k,t,l,r,i,arm,z in truth if t=='L' and arm=='B'}
assert len(target)==188
assert all(boxes[e.case,'L',e.i,'old']==base[e.case,e.i] for e in target.itertuples())
def digest(b):return hashlib.sha256(json.dumps(b,separators=(',',':')).encode()).hexdigest()
audit=[];edits=[];copy=dict(base);details=[]
for e in target.itertuples():
 k=e.case;i=e.i;c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 rawb=sc['truth'][tr][i][0];g=proxy(raw(i)[0],rawb)
 p=cloud(i,g);P={i:p};G={i:g}
 old=base[k,i];assert evaluate(i,old)[0]==e.ok
 mref=mask(p,g)
 def inspect_box(x):
  m=mask(p,x);overlap=(m&mref).sum();pts=local(p[m&mref],x)
  gap=max(np.r_[half(x)-pts.max(0),half(x)+pts.min(0)]) if len(pts) else 999
  ok,s,d,a,u=evaluate(i,x)
  return dict(ok=ok,strict=s,center=d,yaw=a,iou=u,purity=float(overlap/max(1,m.sum())),recall=float(overlap/mref.sum()),gap=float(gap))
 b=inspect_box(old)
 reason='protected' if e.ok else 'no_passing_candidate'
 chosen='old';y=old
 if not e.ok:
  group=pool[(pool.case==k)&(pool.task=='L')&(pool.i==i)&(pool.tag!='old')].sort_values('quality',ascending=False)
  for rank,alt in enumerate(group.itertuples(),1):
   x=boxes[k,'L',i,alt.tag];v=inspect_box(x)
   assert v['ok']==alt.ok
   if not v['ok']:continue
   # Review every passing alternative. Never edit a protected cuboid.
   q=cloud(i,x);m=mask(q,x);v0=q-np.array(rawb[0]);v0[:,2]=q[:,2]
   plane=ground(v0,rawb[0][2]-.25*rawb[1][2])
   nroad=None if plane is None else int((m&(abs(q[:,2]-v0[:,0]*plane[0]-v0[:,1]*plane[1]-plane[2])<=.08)).sum())
   near=np.zeros(len(q),bool)
   for other,seq in sc['truth'].items():
    if other!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],x[0]))<18:near|=mask(q,seq[i][0])
   neigh=int((near&m).sum())
   details.append(dict(case=k,i=i,rank=rank,tag=alt.tag,road=nroad,neighbor=neigh,score=alt.quality,**v))
   if chosen!='old':continue
   reason='review_ground_or_neighbor'
   if nroad!=0 or neigh:continue
   chosen=alt.tag;y=x;reason='offline_pass'
   edits.append(dict(case=k,scene=c['scene'],track=tr,i=int(i),before=old,after=y,method=chosen,rank=rank,original_sha256=digest(old),status='offline_reference_only'))
   copy[k,i]=y
 a=inspect_box(y)
 assert a['ok']>=b['ok']
 if e.ok:assert digest(old)==digest(y)
 audit.append(dict(case=k,scene=c['scene'],track=tr,i=i,brake=e.brake,turn=e.turn,risk=1-e.quality,tag=chosen,decision=reason,**{'before_'+t:x for t,x in b.items()},**{'after_'+t:x for t,x in a.items()}))
assert len(copy)==len(base) and len(edits)==sum(base[z]!=copy[z] for z in base)
pd.DataFrame(details).to_csv(dest/'review_candidates.csv',index=False)
df=pd.DataFrame(audit).sort_values('risk',ascending=False)
df.to_csv(dest/'qc188.csv',index=False)
df.query('before_ok==0 and after_ok==0').to_csv(dest/'remaining.csv',index=False)
(dest/'patch.json').write_text(json.dumps(edits,indent=1))
(dest/'offline_long.json').write_text(json.dumps([dict(case=k,i=i,track=lookup[k]['track'],scene=lookup[k]['scene'],center_xyz=x[0],size_wlh=x[1],rotation_wxyz=x[2]) for (k,i),x in copy.items()]))
print(df.decision.value_counts())
print(df.groupby(['brake','turn'])[['before_ok','after_ok']].sum())
print(df[df.tag!='old'][['case','i','tag','before_iou','after_iou']].round(3).to_string(index=False))
