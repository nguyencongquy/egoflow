import numpy as np,pandas as pd
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.ensemble import ExtraTreesClassifier
from pathlib import Path
import joblib
df=pd.read_csv('quality.csv',dtype={'case':str})
key=['case','task','i']
f=df.query("tag!='old'").merge(df.query("tag=='old'"),on=key,suffixes=['','_old'],validate='many_to_one')
# No scores from models trained with the validation log. Input is raw sensor features only.
a=[s for s in df if s.startswith('x_')]
X=f[a+[s+'_old' for s in a]+['shift','rotate']]
X=pd.concat([X,pd.DataFrame({s+'_diff':f[s]-f[s+'_old'] for s in a}),pd.get_dummies(f.tag,dtype=int)],axis=1)
for tr,te in LeaveOneGroupOut().split(X,groups=f.log):
 model=ExtraTreesClassifier(n_estimators=180,max_features=.4,min_samples_leaf=5,n_jobs=3,random_state=77)
 model.fit(X.iloc[tr],(f.ok-f.ok_old).iloc[tr])
 assert list(model.classes_)==[-1,0,1]
 f.loc[te,['harm','neutral','rescue']]=model.predict_proba(X.iloc[te])
 joblib.dump(model,'models/paired-'+f.log.iloc[te[0]]+'.joblib',compress=1)
f['value']=f.rescue-4*f.harm
f['approve']=(f.value>.10)&(f.harm<=.025)&(f.quality_old<.35)&(f.quality>f.quality_old)&(f['shift']<=1.2)&(f.rotate<=10)
f.to_csv('pairs.csv',index=False)
g=f.query('approve').sort_values('value',ascending=False).drop_duplicates(key)
d=pd.read_csv('decisions.csv',dtype={'case':str})
d=d.merge(g[key+['tag','rescue','harm','ok']].rename(columns={'tag':'proposal','ok':'result'}),on=key,how='left')
d.result=d.result.fillna(d.ok)
d.to_csv('second_pass.csv',index=False)
for grp in [d[d.base.notna()],d.query("task=='L'"),d.query("task=='I'")]:
 print(len(grp),sum(grp.proposal.notna()),sum(grp.result>grp.ok),sum(grp.result<grp.ok))
print(d[d.base.notna() & d.proposal.notna()][['case','i','ok','proposal','result','rescue','harm']].to_string(index=False))
