exec(open('inputs.py').read())
exec(open('../V8_research/guarded.py').read())
import pandas as pd,v7
dest=Path('../V8_research')
exclude={c['track'] for c in cases}
rows=[];meta=[]
for name,sc in ds.items():
 for tr,seq in sc['truth'].items():
  if tr not in exclude:continue
  c=next(c for c in cases if c["track"]==tr)
  if c["id"].startswith("0"):continue
  cat=next(iter(seq.values()))[1]
  if cat not in ('vehicle.car','vehicle.bus.rigid','vehicle.truck'):continue
  starts=[j for j in sorted(seq) if (j>c["a"]+16 or j+16<c["a"]) and all(i in seq for i in range(j,j+17))]
  if not starts:continue
  for l in starts:
   r=l+16
   a,b=[proxy(raw(i)[0],seq[i][0]) for i in (l,r)]
   if a and b:break
  row=dict(scene=name,track=tr,cat=cat,l=l,r=r,eligible=int(bool(a and b)),gate=0)
  meta.append(row)
  if not a or not b:continue
  if delta(a,b)[0]>.18:continue
  pl,pr=cloud(l,a),cloud(r,b)
  seeds=stable(a,b,pl,pr,cat)
  if seeds is None:continue
  row['gate']=1
  S=v7.state(a,b,clock(r)-clock(l),pl,pr,cat)
  G={i:proxy(raw(i)[0],seq[i][0]) for i in range(l+1,r)}
  P={i:cloud(i,g) for i,g in G.items() if g}
  for y in predict(sc,tr,cat,l,r,a,b)[0]:
   i=y.frame_index;z=geometry(y)
   x,status=v7.interval(z,cloud(i,z),a,b,cat,S,clock(i)-clock(l))
   if status!='scan':x=None
   alt=guarded(a,b,seeds,cloud(i,a),x)
   rows.append(dict(scene=name,track=tr,i=i,changed=int(alt is not x),valid=int(bool(G[i])),base=evaluate(i,x)[0],after=evaluate(i,alt)[0]))
m=pd.DataFrame(meta);m.to_csv(dest/'disjoint_ids.csv',index=False)
print(len(m),m.eligible.sum(),m.gate.sum(),flush=True)
if rows:
 h=pd.DataFrame(rows);h.to_csv(dest/'disjoint.csv',index=False)
 print(h.groupby('scene')[['valid','base','after','changed']].sum(),sum(h.after<h.base),sum(h.after>h.base))
 print(h.groupby('track')[['base','after']].min().sum())
