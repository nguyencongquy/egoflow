s=open('v1.py').read().replace('if speed<.18 or','if speed<.18 and dt>1.4 and t<=dt and abs(w)<.03:\n   return tuple(b[0]+v*t),tuple(b[1]),tuple(quat_mul(quat_from_yaw(w*t),b[2]))\n  if speed<.18 or').replace('if not ped:\n  ratio','if not ped and speed>1.6 and t<=.55 and abs(w)<.035:\n  return (b[0][0]+v[0]*t,b[0][1]+v[1]*t,b[0][2]),tuple(b[1]),tuple(b[2])\n if not ped:\n  ratio')
s=s.replace(" if u is None:return prior,'plane'",""" if u is None:
  if len(p)<15:return prior,'plane'
  u=[0,0,np.quantile(p[:,2],.08)]""")
s=s.replace('radius=3.5','radius=4.5').replace('v=p[(p[:,2]>-1.4)&(p[:,2]<.85)]','v=p[(p[:,2]>-1.6)&(p[:,2]<1.6)]').replace('-.18*math.log(len(r))','-.48*math.log(len(r))')
s=s.replace('if math.hypot(mid[0],mid[1])>radius:', '''if not ped and not truck:
  # Merge scan stripes separated on the roof or the far face.
  dist=.95 if not bus else 1.65
  for _ in range(4):
   cur=p[m];near=cKDTree(cur).query(p)[0]<dist
   take=np.isin(lab,np.unique(lab[near]))
   lim=np.maximum([l,w],[4.75,2.28]) if not bus else [12.65,3.12]
   if np.all(np.ptp(p[take,:2],axis=0)<=np.array(lim)+[.32,.5]):m=take
   else:break
  r=p[m];mid=(r.min(0)+r.max(0))/2
 if math.hypot(mid[0],mid[1])>radius:''')
s=s.replace(' r=p[m];test=', ''' if not ped and not truck and len(r)>80:
  # A long rigid target can have isolated returns on its opposite end.
  lower=r.min(0);upper=r.max(0)
  span=upper-lower
  bounds=np.maximum([l,w],[4.55,2.1]) if not bus else np.array([12.1,2.9])
  margin=np.maximum([.16,.12],bounds-span[:2]+.09)
  m|=((p[:,:2]>lower[:2]-margin)&(p[:,:2]<upper[:2]+margin)).all(1)&(cKDTree(r).query(p)[0]<2.0)
 r=p[m]
 if len(r)>12:
  idx=np.where(m)[0];nn=cKDTree(r).query(r,k=2)[0][:,1]
  for axis in [0,1]:
   order=np.argsort(r[:,axis])
   for i,j in [(0,1),(-1,-2)]:
    if abs(r[order[i],axis]-r[order[j],axis])>.5 and nn[order[i]]>.65:m[idx[order[i]]]=False
 r=p[m];test=''')
s=s.replace(' x=mul(r,R(da))',''' if len(r)>100 and not bus and not truck:
  front=r[(r[:,0]>np.max(r[:,0])-.38)&(abs(r[:,1]-np.median(r[:,1]))<.72)&(z[m]<1)]
  if len(front)>len(r)*.18 and np.ptp(front[:,1])>.9:
   dy=front[:,1]-front[:,1].mean()
   da=np.clip(-np.arctan(np.dot(dy,front[:,0])/np.dot(dy,dy)),-.12,.12)*.6
 x=mul(r,R(da))''')
open('motion.py','w').write(s)
