exec(open('inputs.py').read())
import pandas as pd,sys
from pathlib import Path
from scipy.ndimage import median_filter
dest=Path('../V8_motion');sys.path.insert(0,str(dest.resolve()))
from bidir import candidates,solve
f=pd.read_csv("paired.csv",dtype={'case':str}).query("task=='L'")
lookup={c['id']:c for c in cases}
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
out=[];traces=[]
for k,d in f.groupby('case'):
 c=lookup[k];tr=c['track'];cat=c['cat'];sc=ds[c['scene']]
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0])
 def ref(i):return proxy(raw(i)[0],sc['truth'][tr][i][0])
 a,b=ref(l),ref(r)
 times=np.array([clock(i)-clock(l) for i in range(l,r+1)])
 ts=times/times[-1]
 def read(j,o,radius):
  p,tree=raw(l+j);return p[sorted(tree.query_ball_point(o[:2],radius))]
 states=candidates(a,b,cat,ts,read)
 fw,bw=solve(states,ts) if states else ({},{})
 # Ground truth and motion strata accessed after inference.
 G={i:ref(i) for i in range(l+1,r)}
 P={i:cloud(i,z) for i,z in G.items() if z}
 N=[sc['truth'][tr][i][0] for i in range(l,r+1)]
 pos=np.array([x[0][:2] for x in N])
 span=np.linalg.norm(pos-pos[0],axis=1).max()
 speed=median_filter(np.linalg.norm(np.diff(pos,axis=0),axis=1)/np.diff(times),3,mode='nearest')
 drop=max(speed[:j-2].max()-speed[j] for j in range(3,len(speed)))
 heading=np.rad2deg(np.ptp(np.unwrap([yaw(x[2]) for x in N])))
 for e in d.itertuples():
  i=e.i;j=i-l;x=pred.get((k,i))
  assert evaluate(i,x)[0]==e.B_pass
  cand=states[j] if states else []
  agree=j in fw and fw[j]==bw.get(j)
  z=cand[fw[j]][1] if agree else None
  rawbox=z if z is not None else x
  y=x if x is not None else z
  row=dict(case=k,scene=c['scene'],cat=cat,span=span,heading=heading,drop=drop,vehicle=cat.startswith('vehicle'),moving=span>.5,brake=drop>=2,turn=heading>=15,l=l,r=r,i=i,valid=e.valid,base=e.B_pass,emit=e.B_emitted,n=len(cand),agree=int(agree),fw=int(j in fw),bw=int(j in bw),new=int(x is None and y is not None),changed=int(z is not None),bank=max([e.B_pass]+[evaluate(i,o[1])[0] for o in cand]))
  for label,box in [('free',rawbox),('safe',y),('first',x if x or j not in fw else cand[fw[j]][1])]:
   ok,s,center,ang,iou=evaluate(i,box)
   row.update({label:ok,label+'_strict':s,label+'_center':center,label+'_yaw':ang,label+'_iou':iou})
  if row['new']:
   traces.append([k,i,y])
   p=cloud(i,y);m=mask(p,y)
   row['npoints']=m.sum()
   row['other']=max([0]+[(m&mask(p,seq[i][0])).sum() for t,seq in sc['truth'].items() if t!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],y[0]))<15])
  out.append(row)
 print(k,flush=True)
dump(dest/'drafts.json',traces)
pd.DataFrame(out).to_csv(dest/'frames.csv',index=False)
