from config import *
from walk import measure,wrap
from plane import floor
from copy import deepcopy
base=load('../frame_qc/plot.json');labels=load('../frame_qc/labels.json')
out={k:[] for k in base};audit=[];rows=[]
def side(k,i):
 p,g=roi(k,i);v=p[p[:,1]<-.42] if k=='04' else p[p[:,1]>half(g)[1]-.36]
 fit=least_squares(lambda a:v[:,1]-a[0]-v[:,0]*a[1],[np.median(v[:,1]),0],loss='soft_l1',f_scale=.025)
 return np.degrees(yaw(g[2])+np.arctan(fit.x[1])),np.ptp(v[:,0]),np.median(abs(fit.fun))
def xyz(k,i):
 p,g=roi(k,i);return mul(p,rot(g[2]).T)+g[0]
def angle(k,i):
 if k in ['01','05']:
  ids=list(range(13,19)) if k=='01' else [0,11,12,13,14]
  fit=[side(k,j) for j in ids]
  angles=[t for t,l,d in fit if l>1.7 and d<.035]
  dist=cKDTree(np.vstack([xyz(k,j) for j in ids])).query(xyz(k,i))[0]
  support=np.mean(dist<.23)
  assert len(angles)>=3 and np.ptp(angles)<2 and support>.8
  return np.median(angles),f'F{ids} · {support:.0%} điểm cách scan khác dưới 23 cm · trục {min(angles):.2f}…{max(angles):.2f}°'
 if k=='04':
  a,l,d=side(k,i);pre=side(k,i-1)[0];post=side(k,i+1)[0]
  assert abs(a-(pre+post)/2)<3 and d<.04 and l>2.5
  return a,f'Cạnh {l:.2f} m · dư trung vị {100*d:.1f} cm · F{i-1} và F{i+1} {pre:.2f}° / {post:.2f}°'
def refit(k,i,Q,s,g,heading):
 t=float(heading-np.degrees(yaw(g[2])));A=mul(Q,R(t));lo=A[s].min(0)-.003;hi=A[s].max(0)+.003
 inside=((A>=lo)&(A<=hi)).all(1)
 assert np.array_equal(inside,s),(k,i,inside.sum(),s.sum())
 quat=quat_mul(g[2],quat_from_yaw(float(np.radians(t))))
 center=np.array(g[0])+rot(quat).dot((lo+hi)/2)
 labels[k][str(i)]=dict(center_xyz=center.tolist(),rotation_wxyz=list(quat),size_wlh=(hi-lo)[[1,0,2]].tolist(),visibility=r['state'])
 r.update(delta=round(t,4),yaw_new=round(heading,4),new_length=round(hi[0]-lo[0],3),points=int(sum(s)))
 b.update(fit=[lo.tolist(),hi.tolist()],p=np.c_[A,s].round(6).tolist())
def entry(k,i,decision,evidence,heading=''):
 audit.append(dict(case=k,frame=i,action=decision,evidence=evidence,new_yaw=heading))
for k,seq in base.items():
 c=cases[int(k)-1];sc=ds[c['scene']];key=c['track']
 if k=='06':
  labels[k]={}
  for a in seq:
   i=a['row']['frame'];m=measure(ds['scene-0553'],'340ccb3c0dcb492eaa032f0e4e3017bb',i)
   entry(k,i,'Thay bằng scene-1094 F14–16',f'Trục thân cũ {m[1]%180:.1f}° · tỉ số PCA {m[2]:.1f}' if m else 'Thiếu điểm thân')
  seq=[{'row':{'frame':i,'case':k,'state':'full'}} for i in [14,15,16]]
  M=[measure(sc,key,i) for i in [14,15,16]]
  track=np.degrees(np.arctan2(*(M[-1][0]-measure(sc,key,10)[0])[::-1]))
 for b in seq:
  r=b['row'];i=r['frame'];j=str(i)
  if k=='07' and i<19:
   if j in labels[k]:
    del labels[k][j];entry(k,i,'Dời cửa sổ sang F19–29','F16 chỉ 5 điểm tham chiếu, F17 mất quan sát. Không nối yaw qua đoạn mất xe.')
   continue
  if k=='06':
   g=sc['truth'][key][i][0];h=half(g);q=local(sc['frames'][i],DATA,g,3);q=q[(abs(q)<h+[1.,.9,.55]).all(1)]
   u,n,cond=floor(k,i,g,h);z=height(q,u)
   s=(abs(q)<=h+[.035,.035,.03]).all(1)&(z>.08)
   _,axis,ratio,num=M[i-14];angle6=track+wrap(axis-track)
   print(i,track,angle6,ratio,num,s.sum(),np.ptp(q[s],0))
   assert abs(angle6-track)<16 and ratio>3 and num>=10
   r.update(old_length=None,yaw_old=None,reason=f'Trục thân PCA · {num} điểm · hướng đi {track:.1f}°',removed=0,added=int(sum(s)))
   b.update(old=None,h=h.tolist());refit(k,i,q,s,g,angle6)
  else:
   b['old']=deepcopy(b['fit']);r.update(old_length=r['new_length'],delta=0.,yaw_old=r['yaw_new'],removed=0,added=0)
   if 'ngắn' in r['reason']:
    target,why=angle(k,i);g0=boxes[k][j];g=[g0['center_xyz'],g0['size_wlh'],labels[k][j]['rotation_wxyz']]
    p=local(sc['frames'][i],DATA,g,3);h=half(g)
    q=p[(abs(p)<h+[1.,.9,.55]).all(1)]
    s=np.array(b['p'])[:,3]>0;assert np.max(abs(q-np.array(b['p'])[:,:3]))<.00002
    refit(k,i,q,s,g,target);r['reason']=why;entry(k,i,'Fit lại',why,r['yaw_new'])
  out[k].append(b);rows.append(r)
dump('labels.json',labels);dump('plot.json',out);dump('roster.json',[dict(id=c['id'],scene=c['scene'],log=ds[c['scene']]['log'],track=c['track'],cat=c['cat'],a=out[c['id']][0]['row']['frame'],b=out[c['id']][-1]['row']['frame']) for c in cases])
for name,data in [('quality',rows),('audit17',audit)]:
 with open(name+'.csv','w') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
assert len(audit)==17
