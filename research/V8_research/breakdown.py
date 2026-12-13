import pandas as pd,numpy as np
f=pd.read_csv("frames.csv")
assert len(f)==1065 and f.ok.sum()==357 and f.valid.sum()==1035
def issue(r):
 if not r.valid:return 'missing'
 if not r.emit:return 'no_box'
 if not r.strict:return 'geometry'
 if not r.ok:return 'fit'
 return 'pass'
f['issue']=f.apply(issue,axis=1)
g=f.query('valid==1').copy()
for c in ['pose','shape','rebox','perfect_set','native_end','bank','raw','tight','wide','hold','legacy']:
 print(c,'pass',g[c].sum(),'rescue',g[g.ok==0][c].sum(),'whole',f[c].fillna(0).groupby(f.case).min().sum())
print(f.issue.value_counts())
for name,d in g.groupby('issue'):
 print(name,len(d),d[['points','offset','native_err','chord_err','native_angle','chord_angle','center','yaw','iou','purity','recall']].median().round(3).to_list(),'risks',d.id_risk.sum())
print('strict fail',len(g.query('issue=="geometry" and center>.30')),len(g.query('issue=="geometry" and yaw>5')))
print('tight fail',sum((g.issue=='fit')&(g.gap>.1)),sum((g.issue=='fit')&(g.recall<.9)),sum((g.issue=='fit')&(g.purity<.9)))
print('only edge errors',g.groupby('step').ok.agg(['sum','count']).T.to_string())
s=f.groupby('case').agg(scene=('scene','first'),cat=('cat','first'),l=('i','min'),r=('i','max'),distance=('span','first'),fixed=('fixed','first'),valid=('valid','sum'),ok=('ok','sum'),strict=('strict','sum'),risk=('id_risk','sum'),minpoints=('points','min'),bank=('bank','sum'))
s['l']-=1;s['r']+=1
s=s.join(pd.crosstab(f.case,f.issue).drop(columns=['pass']))
s['pattern']=f.groupby('case').issue.apply(lambda a:''.join({'missing':'?','no_box':'-','geometry':'G','fit':'F','pass':'.'}[x] for x in a))
s.to_csv('segments.csv')
print('cases',s[['risk','no_box','geometry','fit','missing']].gt(0).sum(),len(s.query('valid==15 and no_box==0')))
print(s.groupby('cat').agg({'ok':['sum','size'],'valid':'sum','strict':'sum','risk':'sum'}))
print(s.groupby(pd.cut(s.distance,[-1,.5,3,10,1000]),observed=True).agg({'ok':['sum','size'],'valid':'sum','strict':'sum','risk':'sum'}))
print(s.nlargest(7,'ok')[['cat','distance','pattern','bank']])
print(g.groupby(pd.cut(g.points,[0,12,30,100,10000]),observed=True).ok.agg(['sum','size','mean']))
print('native vs visible shift',g[['offset','native_err','chord_err']].median())
print('fixed',s.fixed.sum(),'zeros',(s.ok==0).sum(),'median',s.ok.median())
