import pandas as pd,numpy as np
f=pd.read_csv('frames.csv')
g=f.groupby('case')
v=f[f.valid==1];e=f[f.geo.notna()]
f['covered']=f.valid*f.emit
s=g[['valid','covered','passed','geo','tight','v7','V8_quality','V9_cluster','V10','V11','native_auto','auto_geo','auto_pass','c10','iou95','wide','score5','score15','native_095']].sum().astype(int)
s['category']=g.cat.first()
s['move']=g.move.first()
s['reason']=np.select([s.valid<15,s.covered<15,s.geo<15,s.passed<15],['no_ref','no_box','geometry','points'],'pass')
s['first']=f[f.passed==0].groupby('case').i.min()
s.to_csv('segments.csv')
print(s.reason.value_counts())
print(pd.crosstab(s.category,s.reason))
print(pd.concat([s.sum(numeric_only=True),(s==15).sum()],axis=1).iloc[:17])
print('valid only',sum(s.passed==s.valid),'covered only',sum((s.passed==s.covered)&(s.covered>0)))
print('criteria',pd.crosstab(e.geo,e.tight))
t=['center','heading','overlap','points_match','faces']
for col in t:
 a=f[[z for z in t if z!=col]].fillna(0).min(axis=1)
 print(col,'failed',sum(e[col]==0),'exclusive',int(a.sum()-426),'whole w/o',sum(a.groupby(f.case).sum()==15))
print('flip full',e.full_flip.sum(),e.full_diff.max(),'self',v.self_ok.sum(),'thin',v.thin.sum(),'under20',sum(v.points<20),'jumps',sum(v.single_shift>.3))
print('sensitivity',v[['ref5','ref15']].sum(),[(sum(v[c]>v.passed),sum(v[c]<v.passed)) for c in ['score5','score15']])
print('proxy v native',v.bias.median(),sum(v.bias>.3),v.ref_iou.median(),'gaps',f.invalid_reason.value_counts())
print('near',s[s.passed>=13][['category','move','valid','covered','geo','passed','reason','v7']])
print('moving',s.groupby(s.move>.5)[['native_auto','auto_geo','passed','covered','valid']].sum())
print('near fail');print(f[(f.case.isin(s[s.passed>=13].index))&(f.passed==0)][['case','i','pattern','ratio','gap','iou','yaw','xyz','points']].round(3).to_string(index=False))
print('purely moving',s[(s.native_auto==15)&(s.move>.5)].index.tolist())
print('log count',f.log.nunique())
