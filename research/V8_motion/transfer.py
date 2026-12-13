exec(open('inputs.py').read())
import pandas as pd,sys,v7
from pathlib import Path
dest=Path('../V8_motion');sys.path.insert(0,str(dest.resolve()))
from bidir import candidates,solve
from strip import strips
from conservative import select
f=pd.read_csv(dest/'frames.csv').groupby('case').first()
lookup={c['track']:c for c in cases}
rows=[];roster2=[]
for name,sc in ds.items():
 for tr,seq in sc['truth'].items():
  cat=next(iter(seq.values()))[1]
  if cat not in ('vehicle.truck','vehicle.car','vehicle.bus.rigid'):continue
  c=lookup.get(tr)
  starts=[j for j in sorted(seq) if all(i in seq for i in range(j,j+17)) and (not c or j>c['a']+16 or j+16<c['a'])]
  if not starts:continue
  def ref(i):return proxy(raw(i)[0],seq[i][0])
  for l in starts:
   r=l+16;a,b=ref(l),ref(r)
   if a and b:break
  meta=dict(scene=name,track=tr,newid=int(not c),l=l,r=r,eligible=int(bool(a and b)))
  roster2.append(meta)
  if not a or not b:continue
  if np.linalg.norm(np.subtract(a[0][:2],b[0][:2]))<4 and cat=='vehicle.car':continue
  times=np.array([clock(i)-clock(l) for i in range(l,r+1)]);ts=times/times[-1]
  def read(j,o,radius):
   p,tree=raw(l+j);return p[sorted(tree.query_ball_point(o[:2],radius))]
  states=candidates(a,b,cat,ts,read);links=strips(a,b,ts,cat,read)
  fw,bw=solve(states,ts) if states else ({},{})
  base={};draft={}
  S=v7.state(a,b,times[-1],cloud(l,a),cloud(r,b),cat)
  for y in predict(sc,tr,cat,l,r,a,b)[0]:
   i=y.frame_index;j=i-l;x=geometry(y)
   z,status=v7.interval(x,cloud(i,x),a,b,cat,S,times[j])
   if status=='scan':base[i]=z;continue
   one=states[j][fw[j]][1] if j in fw and fw[j]==bw.get(j) else None
   two=links[j][0] if links else None
   for z in (two,one):
    if not z:continue
    w,length,h=z[1]
    if np.all(np.array([w,length,h])>=([1.7,8,1.9] if 'bus' in cat else [1.7,1.4,1.2] if 'truck' in cat else [1.25,2.4,.85])):
     draft[i]=z;break
  out=select(base,draft,cloud,cat)
  assert all(out[i] is base[i] for i in base)
  G={i:ref(i) for i in range(l+1,r)};P={i:cloud(i,g) for i,g in G.items() if g}
  for i in G:
   rows.append(dict(**meta,i=i,valid=int(bool(G[i])),before=evaluate(i,base.get(i))[0],wide=evaluate(i,base.get(i) or draft.get(i))[0],safe=evaluate(i,out.get(i))[0],proposed=int(i in draft),accepted=int(i in out and i not in base)))
  print(name,tr[:6],flush=True)
u=pd.DataFrame(roster2);u.to_csv(dest/'additional_ids.csv',index=False)
print(u.groupby('newid').eligible.agg(['size','sum']))
if rows:
 z=pd.DataFrame(rows);z.to_csv(dest/'additional_frames.csv',index=False)
 print(z.groupby('newid')[['valid','before','wide','safe','proposed','accepted']].sum())
