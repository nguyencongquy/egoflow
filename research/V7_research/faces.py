exec(open('inputs.py').read())
import pandas as pd
pred={(k,i):tup(x) for d in 'XZ' for k,t,l,r,i,arm,x in load(d+'/boxes.json') if arm=='B' and t=='L'}
lookup={c['id']:c for c in cases}
rows=[]
for (k,i),x in pred.items():
 c=lookup[k];sc=ds[c['scene']];tr=c['track'];cat=c['cat']
 g=proxy(raw(i)[0],sc['truth'][tr][i][0])
 if not g:continue
 G={i:g};p=cloud(i,g);P={i:p}
 ok,s,*_=evaluate(i,x)
 if not s:continue
 m=mask(p,x);n=mask(p,g);q=local(p[m&n],x)
 gap=np.r_[half(x)-q.max(0),half(x)+q.min(0)] if len(q) else np.full(6,np.inf)
 rows.append([k,i,ok,len(q)>=.9*max(m.sum(),n.sum()),*gap])
h=pd.DataFrame(rows,columns=['case','i','pass','both','x+','y+','z+','x-','y-','z-'])
h.to_csv('../V7_research/faces.csv',index=False)
q=h.iloc[:,4:];print('strict',len(h),'pass',h['pass'].sum(),'combined over 10 cm by face',(q>.1).sum().to_dict())
print('bad axes',[(i,(q[[i+'+',i+'-']].max(axis=1)>.1).sum()) for i in 'xyz'])
print('over by z only',((q[['z+','z-']].max(axis=1)>.1)&(q[['x+','y+','x-','y-']].max(axis=1)<=.1)).sum())
print('sensitivity',[(t,((q.max(axis=1)<=t)&h.both).sum()) for t in (.05,.1,.15,.2)])
