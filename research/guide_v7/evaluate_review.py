exec(open('inputs.py').read())
import pandas as pd,v7,review
rows=[]
lookup={c['id']:c for c in cases}
for tag in 'XZ':
 trace={(k,i):tup(x) for k,t,l,r,i,arm,x in load(tag+'/boxes.json') if arm=='B' and t=='L'}
 for w in pd.read_csv(tag+'/windows.csv').query("task=='L' and eligible==1").itertuples():
  c=lookup[w.case];sc=ds[c['scene']];tr=c['track'];cat=c['cat']
  a,b=w.l,w.r
  G={i:proxy(raw(i)[0],sc['truth'][tr][i][0]) for i in range(a,b+1)}
  P={i:cloud(i,x) for i,x in G.items() if x}
  boxes={i:trace[w.case,i] for i in range(a+1,b) if (w.case,i) in trace}
  boxes.update({a:G[a],b:G[b]})
  j=review.review(a,b,boxes,cloud)
  for name,k in [('mid',(a+b)//2),('risk',j)]:
   orig={i:evaluate(i,boxes.get(i))[0] for i in range(a+1,b)}
   new=orig.copy()
   if k and G[k]:
    for l,r in [(a,k),(k,b)]:
     S=v7.state(G[l],G[r],clock(r)-clock(l),P[l],P[r],cat)
     for y in predict(sc,tr,cat,l,r,G[l],G[r])[0]:
      i=y.frame_index;x=geometry(y)
      z,status=v7.interval(x,cloud(i,x),G[l],G[r],cat,S,clock(i)-clock(l))
      new[i]=evaluate(i,z if status=='scan' else None)[0]
    new[k]=1
   rows.append(dict(case=w.case,policy=name,selected=k,used=int(bool(k and G[k])),net=sum(new.values())-sum(orig.values()),auto=sum(new[i]-orig[i] for i in orig if i!=k),lost=sum(new[i]<orig[i] for i in orig),whole=min(new.values())))
f=pd.DataFrame(rows);f.to_csv('review.csv',index=False)
print(f.groupby('policy')[['used','net','auto','lost','whole']].sum())
