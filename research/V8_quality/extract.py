exec(open("inputs.py").read())
import pandas as pd,sys
dest=Path('../V8_quality');sys.path.insert(0,str(dest.resolve()))
from quality import propose
lookup={c['id']:c for c in cases}
group=sys.argv[1]
pred={(k,t,i):tup(x) for k,t,l,r,i,arm,x in load(group+'/boxes.json') if arm=='B' and t in ('L','I')}
f=pd.read_csv('paired.csv',dtype={'case':str}).query("task in ['I','L']")
data=[];trace=[]
for (k,t,l,r),df in f.groupby(['case','task','l','r']):
 if k[0]!=group:continue
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 def ref(i):
  if group=='0':
   z=labels[k].get(str(i));return field(z) if z and z.get('center_xyz') else None
  return proxy(raw(i)[0],sc['truth'][tr][i][0])
 a,b=ref(l),ref(r)
 def read(j,o,radius):
  p,tree=raw(l+j);return p[sorted(tree.query_ball_point(o[:2],radius))]
 ts=np.array([clock(i)-clock(l) for i in range(l,r+1)])
 old={i-l:pred[k,t,i] for i in df.i if (k,t,i) in pred}
 bank=list(propose(a,b,cat,ts/ts[-1],read,old))
 G={i:ref(i) for i in df.i}
 P={i:cloud(i,g) for i,g in G.items() if g}
 for j,tag,y,feats in bank:
  i=l+j
  ok,s,center,angle,iou=evaluate(i,y)
  if tag=='old':assert ok==df[df.i==i].iloc[0].B_pass
  trace.append([k,t,int(i),tag,tup(y)])
  data.append(dict(case=k,task=t,i=i,log=sc['log'],tag=tag,valid=int(bool(G[i])),ok=ok,strict=s,center=center,angle=angle,iou=iou,shift=delta(y,old[j])[0],rotate=delta(y,old[j])[1],**{'x_'+key:float(val) for key,val in feats.items()}))
 print(k,t,flush=True)
pd.DataFrame(data).to_csv(dest/(group+'.csv'),index=False)
import json; (dest/(group+'.json')).write_text(json.dumps(trace,default=float))
