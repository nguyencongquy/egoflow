exec(open('inputs.py').read())
import pandas as pd, v7
from pathlib import Path
dest=Path('../V8_research')
f=pd.read_csv('paired.csv').query("task=='L'")
lookup={c['id']:c for c in cases}
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
out=[]
for k,d in f.groupby('case'):
 c=lookup[k];tr=c['track'];sc=ds[c['scene']];cat=c['cat']
 l,r=int(d.l.iloc[0]),int(d.r.iloc[0])
 N={i:sc['truth'][tr][i][0] for i in range(l,r+1)}
 G={i:proxy(raw(i)[0],N[i]) for i in N}
 P={i:cloud(i,g) for i,g in G.items() if g}
 def interp(a,b):
  return {y.frame_index:geometry(y) for y in predict(sc,tr,cat,l,r,a,b)[0]}
 chord=interp(G[l],G[r]);full=interp(N[l],N[r])
 S=v7.state(G[l],G[r],clock(r)-clock(l),P[l],P[r],cat)
 # Two-anchor path bank. Refit inside masks derived only from anchor dimensions and current returns.
 def bank(i):
  b=chord[i];p=cloud(i,b);q=local(p,b);h=half(b)
  ans={}
  for tag,margin in [('tight',0),('wide',.16)]:
   take=(abs(q)<=h+margin).all(1)&(q[:,2]>=-h[2]-.035)
   ans[tag]=enclosing(p[take],b)
  ans['raw']=b
  ans['legacy']=v7.v6.interval(b,p,G[l],G[r],cat,S,clock(i)-clock(l))
  x,why=ans['legacy'];ans['legacy']=x if why=='scan' else None
  ans['hold']=enclosing(p[mask(p,G[l])],G[l])
  return ans
 dist=max(np.linalg.norm(np.subtract(b[0][:2],N[l][0][:2])) for b in N.values())
 for e in d.itertuples():
  i=e.i;b=pred.get((k,i));g=G[i];n=N[i];p=raw(i)[0]
  assert evaluate(i,b)[0]==e.B_pass and bool(g)==bool(e.valid)
  row=dict(case=k,scene=c['scene'],log=sc['log'],cat=cat,i=i,step=i-l,span=dist,fixed=S.fixed,valid=e.valid,emit=e.B_emitted,ok=e.B_pass,strict=e.B_strict,center=e.B_center,yaw=e.B_yaw,iou=e.B_iou)
  row.update(native_err=delta(n,full[i])[0],native_angle=delta(n,full[i])[1],raw_n=int(mask(p,n).sum()))
  if g:
   nmask=mask(p,g)
   row.update(points=nmask.sum(),offset=delta(g,n)[0],chord_err=delta(g,chord[i])[0],chord_angle=delta(g,chord[i])[1])
   # privileged diagnostic uses native full boxes only at endpoints
   row['native_end']=evaluate(i,proxy(p,full[i]))[0]
   for key,x in bank(i).items():row[key]=evaluate(i,x)[0]
   row['bank']=max(row[z] for z in ['tight','wide','raw','legacy','hold','ok'])
   if b:
    m=mask(p,b);hit=m&nmask;q=local(p[hit],b)
    row['purity']=hit.sum()/max(1,m.sum());row['recall']=hit.sum()/nmask.sum()
    row['gap']=max(np.r_[half(b)-q.max(0),half(b)+q.min(0)]) if len(q) else 999.
    row['other']=max([0]+[(m&mask(p,seq[i][0])).sum() for t,seq in sc['truth'].items() if t!=tr and i in seq and np.linalg.norm(np.subtract(seq[i][0][0],b[0]))<15])
    row['id_risk']=int(row['other']>=4 and row['other']>.5*m.sum() and hit.sum()<.2*m.sum())
    for name,x in [('shape',(b[0],g[1],b[2])),('pose',(g[0],b[1],g[2])),('rebox',enclosing(p[hit],b)),('perfect_set',enclosing(p[nmask],b))]:
     row[name]=evaluate(i,x)[0]
  out.append(row)
pd.DataFrame(out).to_csv(dest/'frames.csv',index=False)
