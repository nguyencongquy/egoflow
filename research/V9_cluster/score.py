exec(open("inputs.py").read())
import pandas as pd,sys,json,joblib
v=Path('../V8_quality')
dest=Path('../V9_cluster')
sys.path.insert(0,str(v.resolve()))
from quality import describe
from motion import yaw,turn
from v7 import surface
target=pd.read_csv(v/'target.csv')
bank={(k,i):h for k,i,h in load(dest/'bank.json')}
seeds={(k,i,tag):tup(x) for g in 'XZ' for k,t,i,tag,x in load(v/(g+'.json')) if t=='L'}
lookup={c['id']:c for c in cases}
window=pd.read_csv('paired.csv').query('task=="L"').groupby('case').first()
records=[]
for e in target.itertuples():
 k=e.case;i=e.i
 c=lookup[k];sc=ds[c['scene']];cat=c['cat'];tr=c['track']
 l,r=map(int,window.loc[k,['l','r']])
 a,b=[proxy(raw(j)[0],sc['truth'][tr][j][0]) for j in (l,r)]
 prev=seeds.get((k,i-1,'old'),a if i==l+1 else None)
 nxt=seeds.get((k,i+1,'old'),b if i==r-1 else None)
 theta=yaw(a[2])+(clock(i)-clock(l))/(clock(r)-clock(l))*turn(yaw(b[2])-yaw(a[2]))
 old=seeds[k,i,'old']
 for j,(spec,z) in enumerate(bank[k,i]):
  x=tup(z);p=cloud(i,x);d=surface(p,x)
  f=describe(x,p,d,a,b,prev,nxt,theta,seeds.get((k,i,'bidir')),seeds.get((k,i,'strip')),cat)
  records.append(dict(case=k,i=i,j=j,tag='-'.join(map(str,spec)),log=e.log,shift=delta(x,old)[0],rotate=delta(x,old)[1],**{'x_'+key:value for key,value in f.items()}))
df=pd.DataFrame(records)
for log,group in df.groupby('log'):
 model=joblib.load(v/'models'/(log+'.joblib'))
 df.loc[group.index,'quality']=model.predict_proba(group[model.feature_names_in_])[:,1]
df.to_csv(dest/'blind.csv',index=False)
