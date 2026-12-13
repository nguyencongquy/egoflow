exec(open('inputs.py').read())
from pathlib import Path
import pandas as pd, v7
dest=Path('../V8_research')
f=pd.read_csv('paired.csv').query("task=='L'")
lookup={c['id']:c for c in cases}
rows=[]
for k,d in f.groupby('case'):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0]);N={i:sc['truth'][tr][i][0] for i in range(l,r+1)}
 a,b=[proxy(raw(i)[0],N[i]) for i in (l,r)]
 xy=np.subtract(b[0][:2],a[0][:2]);dist=np.linalg.norm(xy)
 den=clock(r)-clock(l)
 if dist<=.5 or not cat.startswith('vehicle'):continue
 # Compare constant speed against a bounded Hermite curve with endpoint body headings.
 # Derive direction from dot product with the chord so reversing cars stay admissible.
 def tangent(x):
  v=rot(x[2])[:2,0]
  return v*np.sign(v@xy)*dist
 u,v=tangent(a),tangent(b)
 S=v7.state(a,b,den,cloud(l,a),cloud(r,b),cat)
 G={i:proxy(raw(i)[0],N[i]) for i in range(l+1,r)}
 P={i:cloud(i,z) for i,z in G.items() if z}
 for y in predict(sc,tr,cat,l,r,a,b)[0]:
  x=geometry(y);i=y.frame_index
  t=(clock(i)-clock(l))/den
  curve=a[0][:2]+(3*t*t-2*t**3)*xy+t*(1-t)**2*u-t*t*(1-t)*v
  z=(tuple(curve)+(x[0][2],),x[1],x[2])
  alt,status=v7.interval(z,cloud(i,z),a,b,cat,S,clock(i)-clock(l))
  g=G[i]
  rec=d[d.i==i].iloc[0]
  rows.append(dict(case=k,i=i,dist=dist,angle=delta(a,b)[1],valid=int(bool(g)),base=rec.B_pass,curve=evaluate(i,alt if status=='scan' else None)[0],old=delta(g,x)[0] if g else None,new=delta(g,z)[0] if g else None))
m=pd.DataFrame(rows);m.to_csv(dest/'curve.csv',index=False)
print(m.groupby('case').agg({'dist':'first','angle':'first','valid':'sum','base':'sum','curve':'sum','old':'mean','new':'mean'}).round(2))
print(m.case.nunique(),m.valid.sum(),m.base.sum(),m.curve.sum(),sum(m.curve>m.base),sum(m.curve<m.base),m.old.mean(),m.new.mean())
