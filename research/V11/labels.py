exec(open('inputs.py').read())
import pandas as pd
out=Path('../V11')
lookup={c['id']:c for c in cases}
boxes=load(out/'boxes.json')
result=[]
for (k,i),d in pd.read_csv(out/'features.csv').groupby(['case','i']):
 c=lookup[k];cat=c['cat'];sc=ds[c['scene']]
 g=proxy(raw(i)[0],sc['truth'][c['track']][i][0])
 if g is None:continue
 G={i:g};p=cloud(i,g);P={i:p};n=mask(p,g)
 for idx in d.idx:
  x=tup(boxes[idx]);ok,s,err,angle,u=evaluate(i,x)
  m=mask(p,x);nm=(m&n).sum()
  q=local(p[n&m],x)
  gap=max(np.r_[half(x)-q.max(0),half(x)+q.min(0)]) if len(q) else 999.
  result.append([idx,ok,s,err,angle,u,nm/max(m.sum(),1),nm/n.sum(),gap,n.sum()])
pd.DataFrame(result,columns='idx ok strict err angle iou purity recall gap n'.split()).to_csv(out/'answers.csv',index=False)
