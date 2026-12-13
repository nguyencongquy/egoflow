from io_data import *
from geometry import predict, strict,_score
from assistant3d import *
import time,csv,sys,resource
D=mini()
dest=Path(sys.argv[1]);dest.mkdir(exist_ok=True)
out=open(dest/'frames.csv','w')
writer=None
def tup(x):return tuple(map(tuple,x))
def add(c,arm,m,i,b,info,ms):
 global writer
 s=D[c['scene']]; t=s['truth'][c['track']]; f=s['frames'][i];gt=t.get(i)
 near=[k for k,r in s['truth'].items() if k!=c['track'] and i in r and math.dist(b[0][:2],r[i][0][0][:2])<2 and r[i][1].startswith('vehicle')]
 r=dict(id=c['id'],group=c['group'],log=s['log'],scene=c['scene'],track=c['track'],task=m,arm=arm,a=c['a'],b=c['b'],frame=i,ts=f['ts'],dt=(f['ts']-s['frames'][c['a']]['ts'])/1e6,seed=c.get('seed','clean'),draft=json.dumps(b),nearby_vehicle=len(near),required=int(gt is not None),pts='',strict=0,xy='',xyz='',yaw='',iou='',bottom='',dim='',ms=ms,info=json.dumps(info))
 if gt:
  g,cat,vis,n=gt;sc=_score(tup(b),tup(g))
  r.update(pts=n,strict=int(strict(sc,cat)),xy=sc.xy_err_m,xyz=sc.xyz_err_m,yaw=sc.yaw_err_deg,iou=sc.iou_3d,bottom=b[0][2]-g[0][2]-(b[1][2]-g[1][2])/2,dim=math.dist(b[1],g[1]))
 if not writer:writer=csv.DictWriter(out,fieldnames=r);writer.writeheader()
 writer.writerow(r)
def run(c,l,r=None,prev=None):
 a,h=c['a'],c['b'];s=D[c['scene']];fr=s['frames'];root=s['root'];m='I' if r else 'T'
 tic=time.perf_counter()
 if r:
  props=predict(s,'obj',c['cat'],a,h,l,r)[0]
  assert len(props)==h-a-1
 ms=(time.perf_counter()-tic)*1000/max(1,h-a-1)
 tic=time.perf_counter();x=template(fr[a],root,l);x2=template(fr[h],root,r) if r else None
 setup=(time.perf_counter()-tic)*1000
 last=l
 for i in range(a+1,h+(not r)):
  f=fr[i];base=geometry(props[i-a-1]) if r else l
  if prev:
   z=(f['ts']-fr[a]['ts'])/(fr[a]['ts']-fr[a-2]['ts'])
   base=(tuple(np.array(l[0])+z*np.subtract(l[0],prev[0])),l[1],quat_mul(quat_from_yaw(z*math.remainder(yaw(l[2])-yaw(prev[2]),2*math.pi)),l[2]))
   add(c,'extendedCV','P',i,base,{},0)
   if i-a<=2 and f['ts']-fr[a]['ts']<=2000000:add(c,'bounded','P',i,base,{},0)
  elif not r and c['group']!='pairs':add(c,'hold','P',i,l,{},0)
  tic=time.perf_counter()
  prior=base if r or prev else last
  bb,bc,inf=fit(f,root,prior,x2 if r and i-a>h-i else x)
  elapsed=(time.perf_counter()-tic)*1000+(setup if i==a+1 else 0)
  last=bb
  add(c,'A',m,i,base,{'mode':props[i-a-1].method_used if r else ('CV extended' if prev else 'hold')},ms)
  for arm,k in [('B',bb),('BZ',bc)]:add(c,arm,m,i,k,inf,elapsed+ms)
for c in load('manifests/roster.json'):
 c['group']='old' if c['id'].startswith('old') else 'new'
 t=D[c['scene']]['truth'][c['track']]
 for seed in ['clean','noise']:
  c['seed']=seed
  def get(i):return t[i][0] if seed=='clean' else noise(t[i][0],c['track'],i)
  if c['id'].endswith('07'):run(c,get(19),prev=get(17))
  else:run(c,get(c['a']),get(c['b']))
  if c['id']=='03':
   for a,b in [(10,15),(15,19)]:run(dict(c,id='03fix'+str(a),a=a,b=b,group='fix'),get(a),get(b))
  if c['id']=='02':
   for a,b in [(16,20),(12,20),(0,10)]:run(dict(c,id='bus'+str(a),a=a,b=b,group='bus'),get(a),get(b))
  if c['id']=='08':
   for g in [4,8]:run(dict(c,id='gap'+str(g),b=13+g,group='gaps'),get(13),get(13+g))
for kind in ['roll','pairs']:
 groups=load('manifests/'+kind+'groups.json')
 for c in load('manifests/'+kind+'-requests.json'):
  if kind=='roll' and c['panel']!='cold':continue
  c['group']='pairs' if kind=='pairs' else next(g for g in groups[c['id']] if 'warm' not in g)
  run(c,c['box'] if kind=='pairs' else c['anchors'][str(c['a'])])
 print(kind,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
out.close()
