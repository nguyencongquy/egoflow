from io_data import *
ds=mini()
old=load(SCENARIOS/'catalog.json')['cases']
def row(id,n,k,a,b):
 s=ds[n];t=s['truth'][k];ix=range(a,b+1)
 p=np.array([t[i][0][0][:2] for i in ix]);dt=np.diff([s['frames'][i]['ts'] for i in ix])*1e-6
 v=np.linalg.norm(np.diff(p,axis=0),axis=1)/dt
 return dict(id=id,scene=n,track=k,a=a,b=b,cat=t[a][1],log=s['log'],points=[t[i][3] for i in ix],vis=''.join(t[i][2] for i in ix),motion=round(float(np.linalg.norm(p[-1]-p[0])),2),speed=[round(float(np.mean(j)),2) for j in [v[:3],v[-3:]]])
orig=[row('old'+c['id'],c['scene'],c['instance_token'],*c['range']) for c in old]
pool=[]
for n,s in ds.items():
 for k,t in s['truth'].items():
  if k in [c['track'] for c in orig]:continue
  for a in t:
   for id,g,cat in [('04',8,'vehicle.car'),('06',6,'human.pedestrian.adult'),('08',16,'vehicle.car')]:
    if t[a][1]!=cat or not all(i in t and t[i][3]>=10 and t[i][2]=='4' for i in range(a,a+g+1)):continue
    c=row(id,n,k,a,a+g);v,w=c['speed']
    if (id=='04' and v-w>2 and v>3) or (id=='06' and c['motion']>2) or (id=='08' and c['motion']>5):
     pool.append(c)
new=[]
for j,c in enumerate(orig,1):
 id=f'{j:02}'
 if j in (4,6,8):
  choices=sorted([x for x in pool if x['id']==id and x['track'] not in [u['track'] for u in new]],key=lambda x:-min(x['points']))
  print(id,len(choices),choices[:1]);new.append(choices[0]);continue
 a,b={1:(12,19),2:(20,23),3:(10,19),5:(0,13),7:(19,29)}[j]
 new.append(row(id,c['scene'],BUS if j==2 else c['track'],a,b))
dump('manifests/roster.json',orig+new)
dump('manifests/alternates.json',pool)
