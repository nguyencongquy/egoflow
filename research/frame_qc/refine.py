from plane import *
from lines import line
head={}
for k,i,a,g,h,q,s,z,o,n in frames():
 if k!='08':continue
 m=q[s&(q[:,0]>1.95)&(abs(q[:,1])<.65)&(z<.95)]
 x=m[:,0];y=m[:,1]
 reg=least_squares(lambda v:x-v[0]+v[1]*y,[2.,0],loss='soft_l1',f_scale=.02)
 head[i]=np.degrees(yaw(g[2])+np.arctan(reg.x[1]))
new={k:{} for k in D};plots={k:[] for k in D};rows=[]
for k,i,a,g,h,q,s,z,o,n in frames():
 j=str(i);r=a['row'];state=r['state'];t=0.;fit=None;u,count,cond=floor(k,i,g,h)
 Q=q;old=s.copy();note='';gap=None;depth=None;span=0.;edge=0;foreign=extra=0;before=after=None
 isolated=0
 if a['fit']:
  assert count>=20 and u is not None
  w=height(q,u)
  low=np.minimum(z,w) if n>=15 else w
  if k=='03' and i==10:s|=(abs(q)<=h+[.18,.15,.05]).all(1)&(q[:,2]>-h[2]-.025)
  if k=='06' and i==25:s|=(abs(q)<h+[.13,.05,0]).all(1)&(cKDTree(q[old]).query(q)[0]<.13)
  s&=~o&(low>.08)
  idx=np.where(s)[0];pts=q[idx];nn=cKDTree(pts).query(pts,k=2)[0][:,1]
  for axis in [0,1]:
   order=np.argsort(pts[:,axis])
   for e,f in [(0,1),(-1,-2)]:
    if abs(pts[order[e],axis]-pts[order[f],axis])>.50 and nn[order[e]]>.65:
     s[idx[order[e]]]=False
  isolated=len(idx)-int(s.sum())
  score,angle,span,edge=line(q[s],h)
  if k=='08':
   t=round(float(np.median([v for idx,v in head.items() if abs(idx-i)<=2])-np.degrees(yaw(g[2]))),2)
   note='Trung vị hướng cản trước'
  elif k=='06':note='Hướng đi giữ theo track'
  elif score>=10 and span>=1.7 and edge==1:
   t=float(angle);note='Cạnh dọc'
  else:note='Cạnh ngắn, giữ yaw cũ'
  Q=mul(q,R(t));lo=Q[s].min(0)-.003;hi=Q[s].max(0)+.003
  inside=((Q>=lo)&(Q<=hi)).all(1)
  if (inside&~s).any():
   high=Q[inside&~s,2].max()
   if high<np.quantile(Q[s,2],.25):
    s&=Q[:,2]>high+.004
    lo=Q[s].min(0)-.003;hi=Q[s].max(0)+.003
    inside=((Q>=lo)&(Q<=hi)).all(1)
  extra=int((inside&~s).sum());foreign=int((inside&o).sum());depth=round(float(low[s].min()),4)
  size=hi-lo
  if extra or foreign or s.sum()<10 or min(size)<.28:
   print('hold',k,i,extra,foreign,s.sum(),size);state='insufficient';note='Biên chưa đủ căn cứ'
  else:
   fit=[lo.tolist(),hi.tolist()];gap=round(float(size[0]),3)
   quat=quat_mul(g[2],quat_from_yaw(float(np.radians(t))))
   center=np.array(g[0])+rot(quat).dot((lo+hi)/2)
   new[k][j]=dict(center_xyz=center.tolist(),rotation_wxyz=list(quat),size_wlh=size[[1,0,2]].tolist(),visibility=state)
   before=round(float(np.degrees(yaw(g[2]))),2);after=round(float(np.degrees(yaw(quat))),2)
 else:note='Outside' if state=='outside' else 'Không đủ hình học 3D'
 row=dict(case=k,frame=i,state=state,points=int(s.sum()),old_length=r['new_length'],new_length=gap,delta=t,yaw_old=before,yaw_new=after,reason=note,span_m=span,plane_inliers=count,condition=cond,min_height_m=depth,removed=int((old&~s).sum()),added=int((s&~old).sum()),extra_inside=extra,neighbor_overlap=foreign,isolated=isolated)
 rows.append(row)
 plots[k].append(dict(row=row,old=a['fit'],fit=fit,h=h.tolist(),p=np.c_[Q,s].round(5).tolist()))
dump('labels.json',new);dump('plot.json',plots)
with open('quality.csv','w') as f:
 wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
for k in new:
 rs=[r for r in rows if r['case']==k];print(k,len(new[k]),*[sum(int(bool(r[key])) if key=='delta' else r[key] for r in rs) for key in ['removed','added','delta']])
