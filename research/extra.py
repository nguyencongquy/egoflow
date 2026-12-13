from io_data import *
from geometry import predict,measure
from assistant3d import *
import pandas as pd
ds=mini();out=[]
for c in load('manifests/alternates.json'):
 if c['id']!='08':continue
 n,k,a,b=[c[i] for i in ('scene','track','a','b')];s=ds[n];t=s['truth'][k]
 p=predict(s,'obj',c['cat'],a,b,t[a][0],t[b][0])[0]
 m=[measure(x,t[i][0],c['cat']) for i,x in enumerate(p,a+1)]
 out.append(dict(scene=n,track=k,a=a,b=b,hits=sum(x['strict'] for x in m),minpoints=min(c['points'])))
pd.DataFrame(out).to_csv('results/posthoc97.csv',index=False)
s=ds['scene-0757'];c=load('manifests/roster.json')[-1];t=s['truth'][c['track']]
p=predict(s,'obj',c['cat'],20,29,t[20][0],t[29][0])[0]
dump('results/posthoc08.json',[measure(x,t[i][0],c['cat']) for i,x in enumerate(p,21)])
z=pd.read_csv('results/frames.csv')
p=z.query("group=='pairs' and arm in ['A','B','BZ']").pivot(index=['scene','track','frame'],columns='arm',values='strict')
print('pairs',p.sum().to_dict(),((p.B==1)&(p.A==0)).sum(),((p.B==0)&(p.A==1)).sum())
rows=[]
for c in load('manifests/roster.json')[8:]:
 s=ds[c['scene']];a=c['a'];f=s['frames'][a];gt=s['truth'][c['track']][a][0]
 props=load('results/studioA.json')[c['id']]['proposals']
 from geometry import _score,strict
 sc=[_score(tuple(tuple(x[k]) for k in ['center_xyz','size_wlh','rotation_wxyz']),gt) for x in props]
 rows.append(dict(id=c['id'],count=len(sc),any_strict=any(strict(x,c['cat']) for x in sc),best_iou=max(x.iou_3d for x in sc)))
pd.DataFrame(rows).to_csv('results/firstbox.csv',index=False)
print('firstbox',rows)
