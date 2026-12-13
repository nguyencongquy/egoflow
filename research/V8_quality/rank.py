import pandas as pd,numpy as np, json
from pathlib import Path
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.metrics import roc_auc_score,average_precision_score
import joblib
def read(s):return pd.read_csv(s,dtype={'case':str})
f=pd.concat([read(g+'.csv') for g in '0XZ'],ignore_index=True)
f=f[f.valid==1].reset_index(drop=True)
X=f.filter(regex='^x_')
assert np.isfinite(X.to_numpy()).all()
folds=LeaveOneGroupOut()
f['quality']=np.nan
Path('models').mkdir(exist_ok=True)
for tr,te in folds.split(X,groups=f.log):
 assert not set(f.log[tr])&set(f.log[te])
 model=ExtraTreesClassifier(n_estimators=160,min_samples_leaf=4,max_features=.65,random_state=207,n_jobs=3)
 model.fit(X.iloc[tr],f.ok.iloc[tr])
 f.loc[te,'quality']=model.predict_proba(X.iloc[te])[:,1]
 joblib.dump(model,'models/'+f.log.iloc[te[0]]+'.joblib',compress=2)
 print('out',f.log.iloc[te[0]][:7],len(te),flush=True)
f.to_csv('quality.csv',index=False)
key=['case','task','i']
old=f[f.tag=='old'].set_index(key)
best=f[f.tag!='old'].sort_values('quality',ascending=False).drop_duplicates(key).set_index(key)
d=old.join(best,rsuffix='_new')
d['oracle']=f.groupby(key).ok.max()
d['gain']=d.quality_new-d.quality
d['change']=(d.quality<=.15)&(d.quality_new>=.55)&(d['gain']>=.45)&(d['shift_new']<1.5)&(d.rotate_new<12)
d['after']=np.where(d.change,d.ok_new,d.ok).astype(int)
d['aggressive']=np.where(d['gain']>0,d.ok_new,d.ok).astype(int)
d=d.reset_index()
m=read('../V8_motion/audit.csv').query('vehicle and moving and valid==1 and emit==1')[['case','i','brake','turn','base']].assign(task='L')
d=d.merge(m,on=key,how='left',validate='one_to_one')
d.to_csv('decisions.csv',index=False)
v=d[d.base.notna()].copy()
assert len(v)==188 and (v.ok==v.base).all() and v.ok.sum()==46
v.to_csv('target.csv',index=False)
for tag,h in [('188',v),('brake',v[v.brake==True]),('turn',v[v.turn==True]),('allL',d[d.task=='L']),('allI',d[d.task=='I'])]:
 print(tag,len(h),'AUC',round(roc_auc_score(1-h.ok,1-h.quality),3),'AP',round(average_precision_score(1-h.ok,1-h.quality),3),'base/oracle/greedy/lost/guard/lost/changes',h.ok.sum(),h.oracle.sum(),h.aggressive.sum(),sum(h.aggressive<h.ok),h.after.sum(),sum(h.after<h.ok),sum(h.change))
print(v[v.change][['case','i','tag_new','quality','quality_new','ok','after']].round(3).to_string(index=False))
