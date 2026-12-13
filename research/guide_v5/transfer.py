exec(open('audit.py').read().split('track = []')[0])
from motion import forecast,turn
from n1_02b.contract import quat_from_yaw
known={c['track'] for c in cases}
separate=[]
for s,sc in ds.items():
 if sc['log'] not in {c['log'] for c in roster}:continue
 for tr,t in sorted(sc['truth'].items()):
  if tr in known:continue
  spans=[v for v in runs([i for i,g in t.items() if g[3]>=8 and g[1] in ['vehicle.car','vehicle.bus.rigid','vehicle.truck','human.pedestrian.adult']]) if len(v)>=9]
  if spans:
   a=spans[0][0];separate.append(dict(scene=s,track=tr,cat=t[a][1],a=a,b=a+8,id='Z'+str(len(separate)+1)))
dump('extra.json',separate)
data=[];fd=[]
for c in cases+separate:
 tr=c['track'];sc=ds[c['scene']];a=c['a'];end=c['b'];cat=c['cat'];k=c['id']
 G={};P={}
 for i in range(a,end+1):
  if k.isdigit():
   v=labels[k].get(str(i));g=field(v) if v and v.get('center_xyz') else None
  else:g=proxy(raw(i)[0],sc['truth'][tr][i][0])
  G[i]=g
  if g:P[i]=cloud(i,g)
 if k.startswith('Z'):
  for name,fn in [('V4',old.guide),('V5',guide)]:
   r,why,t=fn(G[a],cat,a,end,clock,cloud) if G[a] else (a,'missing',[])
   n=max(0,r-a-1);good=0
   if n and G[r]:
    for y in predict(sc,tr,cat,a,r,G[a],G[r])[0]:
     x=geometry(y);i=y.frame_index
     fitted,status=between(x,cloud(i,x),cat,G[a],G[r])
     good+=evaluate(i,fitted if status=='scan' else None)[0]
   data.append(dict(case=k,arm=name,gap=r-a,n=n,good=good,failed=n-good,complete=int(n>0 and good==n)))
 for seq in runs([i for i,b in G.items() if b]):
  if len(seq)<3:continue
  l,r=seq[:2];x,y=G[l],G[r];dt=clock(r)-clock(l)
  for i in seq[2:6]:
   h=clock(i)-clock(r)
   cv=(tuple(y[0]+np.subtract(y[0],x[0])*h/dt),y[1],quat_mul(quat_from_yaw(turn(yaw(y[2])-yaw(x[2]))*h/dt),y[2]))
   for tag,box in [('CV',cv),('damped',forecast(x,y,dt,h,cat))]:
    u=evaluate(i,box);fd.append(dict(case=k,arm=tag,i=i,step=i-r,passed=u[0],strict=u[1],center=u[2],yaw=u[3],iou=u[4]))
save('extra',data);save('forecast',fd)
