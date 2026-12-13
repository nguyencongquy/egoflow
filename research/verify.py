from io_data import *
from assistant3d import *
from geometry import predict,strict,_score
from scipy.spatial import HalfspaceIntersection,ConvexHull
from scipy.optimize import linprog
import pandas as pd
def io(a,b):
 hs=[]
 for c,s,r in [a,b]:
  u=rot(r).T
  for v,h in zip(u,half((c,s,r))):
   for j in (1,-1):hs.append([*(v*j),-h-j*v.dot(c)])
 hs=np.array(hs)
 res=linprog([0,0,0,-1],np.c_[hs[:,:3],np.ones(len(hs))],-hs[:,3],bounds=(None,None))
 if not res.success or res.x[3]<1e-7:return 0
 v=ConvexHull(HalfspaceIntersection(hs,res.x[:3]).intersections).volume
 return v/(np.prod(a[1])+np.prod(b[1])-v)
ds=mini();d=pd.read_csv('results/frames.csv')
errs=[]
for r in d.query("group=='new' and seed=='clean' and arm in ['A','B']").itertuples():
 gt=ds[r.scene]['truth'][r.track][r.frame][0];errs.append(abs(io(json.loads(r.draft),gt)-r.iou))
assert max(errs)<1e-5
print('independent',len(errs),max(errs))
for arm in 'AB':
 e=load('results/standard'+arm+'.json')
 assert e['absence_intervals'][0]['reason']=='outside'
 seen={(f['frame_index'],b['track_id']) for f in e['frames'] for b in f['boxes']}
 required={(f,'lab') for f in [0,1,2,9,10,11,12,13]}
 assert seen==required
 assert required-(seen-{(1,'lab')})=={(1,'lab')}
 assert all(not f['boxes'] for f in e['frames'] if f['frame_index'] in [4,5])
 print(arm,'gap/export OK')
def test(c):
 s=ds[c['scene']];t=s['truth'][c['track']];a,h=c['a'],c['b']
 paths={a:[a]};best=(0,a,a)
 for j in range(a+1,h+1):
  paths[j]=paths[j-1]+[j]
  for i in range(a,j-1):
   pred=predict(s,'x',c['cat'],i,j,t[i][0],t[j][0])[0]
   if all(strict(_score(geometry(x),t[n][0]),c['cat']) for n,x in enumerate(pred,i+1)):
    best=max(best,(j-i,i,j))
    if len(paths[i])+1<len(paths[j]):paths[j]=paths[i]+[j]
 print(c['id'],best,paths[h])
for c in load('manifests/roster.json')[8:]:
 if c['id'] not in ('05','07'):test(c)
c=load('manifests/roster.json')[9];s=ds[c['scene']];t=s['truth'][BUS];f=s['frames'];b=t[20][0];x=template(f[20],DATA,b)
def blind():
 p=predict(s,'bus',c['cat'],20,23,b,t[23][0])[0]
 return [fit(f[i],DATA,geometry(box),x) for i,box in enumerate(p,21)]
a=blind();del t[21],t[22];assert blind()==a
try:template(f[20],Path('cache/nonexistent'),b);raise AssertionError
except FileNotFoundError:pass
assert plane(np.array([[0,0,0.]]),b)==(0,'weak')
assert fit(f[21],DATA,b,np.empty((0,3)))[2]['reason']=='weak'
assert abs(math.degrees(math.remainder(math.radians(179-(-179)),2*math.pi))+2)<1e-8
p=np.array([[1.,3.,.4]])
for u in [f[21]['ego'],f[21]['calib']]:
 r=rot(u['rotation']);assert np.allclose(mul(mul(p,r.T)+u['translation']-u['translation'],r),p)
print('missing scan, weak support, Z, yaw, transforms, hidden labels OK')
assert set(load('manifests/roster.json')[i]['track'] for i in range(8,16)).__len__()==8
def check(required,reported,outside):
 return (required-outside)-reported,reported&outside
assert check({(3,'lab')},set(),set())[0]=={(3,'lab')}
assert check({(3,'lab')},set(),{(3,'lab')})==(set(),set())
assert check({(3,'lab')},{(3,'lab')},{(3,'lab')})[1]
assert all(x[2]['after']>0 for x in a)
assert all(abs(v)<1e-9 for x in load('results/studioA.json').values() for v in x['diff'].values())
print('F3 completeness/absence fixture, A centers OK')
