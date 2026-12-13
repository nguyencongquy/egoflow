exec(open('inputs.py').read())
import pandas as pd,json
dest=Path('../V9_cluster')
v=Path('../V8_quality')
lookup={c['id']:c for c in cases}
df=pd.read_csv(dest/'blind.csv')
bank={(k,i):h for k,i,h in load(dest/'bank.json')}
target=pd.read_csv(v/'target.csv')
qc=pd.read_csv(v/'qc188.csv').set_index(['case','i'])
out=[]
for e in target.itertuples():
 k=e.case;i=e.i
 c=lookup[k];sc=ds[c['scene']];cat=c['cat'];tr=c['track']
 group=df[(df.case==k)&(df.i==i)].sort_values('quality',ascending=False)
 g=proxy(raw(i)[0],sc['truth'][tr][i][0])
 G={i:g};P={i:cloud(i,g)}
 for rank,h in enumerate(group.itertuples(),1):
  ok,s,d,y,u=evaluate(i,tup(bank[k,i][h.j][1]))
  df.loc[h.Index,['ok','rank','center','angle','iou']]=[ok,rank,d,y,u]
 best=group.iloc[0] if len(group) else None
 score=best.quality if len(group) else -1
 pick=int(df.loc[best.name,'ok']) if len(group) else 0
 guard=score>=.55 and e.quality<=.15 and score-e.quality>=.45 and best['shift']<1.5 and best.rotate<12
 out.append(dict(case=k,i=i,decision=qc.loc[(k,i),'decision'],before=e.ok,brake=e.brake,turn=e.turn,n=len(group),best_score=score,chosen=int(guard),guard=pick if guard else e.ok,greedy=pick if score>e.quality else e.ok,top=pick,possible=int(df.loc[group.index,'ok'].sum()>0)))
df.to_csv(dest/'scored.csv',index=False)
f=pd.DataFrame(out);f.to_csv(dest/'ab.csv',index=False)
print(f.groupby('decision')[['before','guard','chosen','greedy','top','possible']].sum())
for key in ['guard','greedy']:print(key,'rescued',sum(f[key]>f.before),'lost',sum(f[key]<f.before))
