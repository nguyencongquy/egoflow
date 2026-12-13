exec(open('inputs.py').read())
import pandas as pd,v6
dest=Path('../V7_research')
f=pd.read_csv('paired.csv',dtype={'case':str})
lookup={c['id']:c for c in cases}
pred={(k,t,i):tup(x) for d in '0XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t in ('L','I','P')}
result=[]
for (k,t,l,r),df in f[f.task.isin(['L','I','P'])].groupby(['case','task','l','r']):
 c=lookup[k];cat=c['cat'];tr=c['track'];sc=ds[c['scene']]
 def ref(i):
  if k.startswith('0'):
   v=labels[k].get(str(i));return field(v) if v and v.get('center_xyz') else None
  return proxy(raw(i)[0],sc['truth'][tr][i][0])
 G={i:ref(i) for i in sorted(set([l,r,*df.i]))}
 P={i:cloud(i,g) for i,g in G.items() if g}
 mid=(l+r)//2
 split={}
 if t=='L' and G[mid]:
  split[mid]=G[mid]
  for a,b in [(l,mid),(mid,r)]:
   u,w=G[a],G[b]
   S=v6.state(u,w,clock(b)-clock(a),P[a],P[b],cat)
   for y in predict(sc,tr,cat,a,b,u,w)[0]:
    i=y.frame_index;z=geometry(y)
    x,status=v6.interval(z,cloud(i,z),u,w,cat,S,clock(i)-clock(a))
    if status=='scan':split[i]=x
 for e in df.itertuples():
  i=e.i;g=G[i];x=pred.get((k,t,i))
  assert bool(g)==bool(e.valid) and evaluate(i,x)[0]==e.B_pass
  row=dict(case=k,task=t,i=i,log=sc['log'],valid=e.valid,base=e.B_pass,emit=e.B_emitted,strict=e.B_strict)
  if split:row.update(midpass=evaluate(i,split.get(i))[0],anchor=int(i==mid))
  if x and g:
   for name,z in [('center',(g[0],x[1],x[2])),('yaw',(x[0],x[1],g[2])),('size',(x[0],g[1],x[2])),('pose',(g[0],x[1],g[2])),('z',((x[0][0],x[0][1],g[0][2]),x[1],x[2]))]:
    row[name]=evaluate(i,z)[0]
   m=mask(P[i],x);n=mask(P[i],g);q=local(P[i][m&n],x)
   row.update(coverage=int(len(q)>=.9*n.sum()),purity=int(len(q)>=.9*m.sum() and len(q)>0),tight=int(len(q)>0 and max(np.r_[half(x)-q.max(0),half(x)+q.min(0)])<=.1))
  result.append(row)
pd.DataFrame(result).to_csv(dest/'diagnostics.csv',index=False)
