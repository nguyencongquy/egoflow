"""Recheck Sol's exported predictions. No generation or changes to Studio."""
from pathlib import Path
import os,sys
import pandas as pd,numpy as np,gzip,glob,json,math
out=Path(__file__).resolve().parent
os.chdir(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else out.parent/'EgoFlow-Keyframe-Study-20261213T0246+0700'/'results')
r=pd.read_csv
q=r('qc-frames.csv');q=q[q.condition=='clean'].copy()
p=r('primary-per-frame.csv.gz')
vals=[]
for f in glob.glob("edges-*.jsonl.gz"):
 for line in gzip.open(f):
  a=json.loads(line)
  if a['condition']!='clean':continue
  st=a['frames'][0]; fail=set();nm=set();best=0;tm=0
  for e in sorted(a['edges'],key=lambda e:(e['a'],e['b'])):
   if e['n']==0:continue
   b=e['a']
   assert e['strict']==(e['ok']==e['n'])
   if not e['strict']:fail.add(b)
   elif b in fail:nm.add(b)
   if b==st and e['strict']:best=e['b']-b;tm=e['seconds']
  vals.append([best,tm,len(nm)>0,st in nm])
v=np.array(vals);print(len(v),np.median(v,axis=0),v[:,2:].sum(0),sum(v[:,0]==0))
print('fold',all(len(set([f['outer'],f['calibration']]+f['train']))==8 for f in json.load(open('folds.json')).values()))
for f in json.load(open('rerun-parity.json')):
 name=f['file'];a=r(name);b=r('../rerun-full/'+name);print(name,[c for c in a if not a[c].equals(b[c])][:10])
print(r('rollout-summary.csv').query('condition=="clean"')[['policy','auto_ok','anchors','edit','pass_rate']].sort_values('auto_ok',ascending=False).head(8))
d=pd.read_json('review-replay.jsonl',lines=True);print(d.query('condition=="clean" and review==1').groupby('policy')[['auto_ok','edit','total']].sum())

def feats(c):
 l=c['left'];h=c['right'];a,b=[c['anchors'][str(k)] for k in (l,h)]
 def y(q):
  w,x,y,z=q;return math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
 return [math.dist(a[0],b[0]),abs((y(a[2])-y(b[2])+math.pi)%(math.pi*2)-math.pi),h-l,c['category']]
f=pd.DataFrame.from_dict({c['id']:feats(c) for c in json.load(open('review-manifest.json'))},orient='index',columns=['dist','angle','gap','category'])
q=q.join(f,on='case')

rows=[]
for level in ['global','scene','log','case']:
 groups=[q] if level=='global' else [g for _,g in q.groupby(level)]
 quota=np.array([len(g)*.2 for g in groups]); n=np.floor(quota).astype(int)
 n[np.argsort(-(quota-n),kind="stable")[:869-n.sum()]]+=1
 for k in ['motion','midpoint','58942-ranker','dist','angle','err']:
  count=expected=mid=0
  for g,m in zip(groups,n):
   if not m:continue
   a=g.sort_values([k,'case','frame'],ascending=[False,True,True]);ct=a[k].iloc[m-1]
   count+=a.bad.iloc[:m].sum()
   mask=a[k]>ct
   expected+=a[mask].bad.sum()+(m-mask.sum())*a[a[k]==ct].bad.mean()
   mid+=g.sort_values(list(dict.fromkeys([k,'midpoint'])),ascending=False,kind='stable').bad.iloc[:m].sum()
  rows.append([level,k,sum(n),count,round(expected,2),mid])
qc=pd.DataFrame(rows,columns=['scope','priority','reviewed','caught_case_frame_tie','expected_random_tie','caught_midpoint_tie'])
qc.to_csv(out/'qc.csv',index=False)
print(qc.to_string(index=False))
u=r("paired-rollout.csv",low_memory=False); print(u[u.policy.isin(['frames-6','fixed-development','speed-yaw','B-logistic-0.1','frames-4'])].groupby(['condition','policy'])[['anchors','auto_ok','edit','oracle_repaired_anchors']].sum())
print(q.groupby("log").apply(lambda g:g.sort_values(['motion','case','frame'],ascending=[False,True,True]).bad.iloc[:round(len(g)*.2)].sum(),include_groups=False).sum())
print('motion breakdown',q.sort_values(['motion','case','frame'],ascending=[False,True,True]).iloc[:869].groupby('log').bad.agg(['size','sum']))

print(p.groupby(['condition','policy','status']).strict.agg(['sum','size']))
for k in ['motion','midpoint','58942-ranker']:
 for order in [[k,'case','frame'], list(dict.fromkeys([k,'midpoint','case','frame']))]:
  g=q.sort_values(order,ascending=[c in ['case','frame'] for c in order]).groupby('case').head(1)
  print(order,g.bad.sum(),len(g))
print('cases zero motion',q.groupby('case').motion.max().eq(0).sum())
print('cases touched',q.sort_values(['motion','case','frame'],ascending=[False,True,True]).iloc[:869].case.nunique())
print('max ranking per scene with controlled rounding: 869 pooled frames, largest remainder allocation by group size. Supplemental comparisons are retrospective.')

