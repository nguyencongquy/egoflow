from pathlib import Path
import pandas as pd,numpy as np,hashlib
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.model_selection import LeaveOneGroupOut
out=Path(__file__).resolve().parent
f=pd.read_csv(out/'features.csv')
y=pd.read_csv(out/'answers.csv',usecols=['idx','ok']).set_index('idx')
X=f.filter(regex='^x[0-9]')
assert np.isfinite(X).all().all()
votes=[]
for train,test in LeaveOneGroupOut().split(f,groups=f.log):
 assert not set(f.log[train])&set(f.log[test])
 tr=np.intersect1d(train,y.index)
 model=ExtraTreesClassifier(n_estimators=140,max_features=.6,min_samples_leaf=6,n_jobs=4,random_state=906)
 model.fit(X.iloc[tr],y.loc[tr,'ok'])
 scores=np.array([t.predict_proba(X.iloc[test].values)[:,1] for t in model.estimators_])
 f.loc[test,'score']=scores.mean(0)
 f.loc[test,'sd']=scores.std(0)
 print(f.log[test[0]],len(tr),len(test),flush=True)
f.to_csv(out/'ranked.csv',index=False)
for (k,i),d in f.groupby(['case','i']):
 old=d[d.tag=='old'].iloc[0]
 best=d.sort_values(['score','idx'],ascending=[False,True]).iloc[0]
 gain=best.score-old.score
 # independent candidate queue, do not edit protected inputs
 guard=best.score>=.50 and gain>=.33 and old.score<=.17
 queue=best.score>=.30 and gain>=.20 and old.score<=.15
 votes.append([k,i,old.idx,best.idx,old.score,best.score,int(guard),int(queue)])
p=out/'picks.csv'
pd.DataFrame(votes,columns='case i original best old_score score guard queue'.split()).to_csv(p,index=False)
(out/'freeze.txt').write_text(''.join(hashlib.sha256((out/file).read_bytes()).hexdigest()+'  '+file+'\n' for file in ['temporal.py','make11.py','features.csv','boxes.json','select11.py','picks.csv']))
