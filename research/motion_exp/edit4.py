s=open('v3.py').read().replace('v[2]=0','v[2]=np.clip(v[2],-.09*speed,.09*speed) if speed>4 else 0').replace('speed>1.6 and t<=.55','1.6<speed<4 and t<=.55').replace('ok=(z>.107)','clearance=.225 if np.linalg.norm(u[:2])>.05 and not ped and h<1.3 else (.13 if bus else .107)\n ok=(z>clearance)').replace(' r=p[m]\n if len(r)>12:', ''' r=p[m]
 if not ped and not bus and len(r)>=20:
  # Fragmented roof strips. Require other returns close to each recovered group.
  local=mul(r,R(side(r,18)));dev=side(r,18)
  mid2=(local.min(0)+local.max(0))/2
  d=abs(mul(p,R(dev))-mid2)
  reach=np.maximum(np.ptp(local,axis=0)[:2], [min(l,4.8),min(w,1.85)])
  space=np.maximum(.5*reach+.1,reach-.5*np.ptp(local,axis=0)[:2])
  space[1]=max(space[1],1.9-.5*np.ptp(local[:,1]))
  candidates=(d[:,:2]<space).all(1)&(z>.22)&(d[:,2]<1.45)
  if candidates.sum()>1:
   v=p[candidates]
   support=cKDTree(v).query(v,k=2)[0][:,1]<.36
   add=np.where(candidates)[0][support]
   if len(add) and np.ptp(np.vstack([r,p[add]]),axis=0)[1]<W+.35:m[add]=True
  r=p[m]
 if len(r)>12:''').replace(' if min(size)<.25',''' # Reject lower returns just inside the fitted volume if compatible with ground.
 raw=mul(mul(points-c,M),R(da));raw[:,2]+=c[2]
 inner=raw[((raw>=lo)&(raw<=hi)).all(1)]
 if len(inner)>len(r):
  v=mul(inner,R(-da))
  low=inner[v[:,2]-v[:,0]*u[0]-v[:,1]*u[1]-u[2]<.09]
  if len(low) and low[:,2].max()<np.quantile(x[:,2],.2):
   valid=x[:,2]>low[:,2].max()+.005
   if valid.sum()>.9*len(x):
    lo=x[valid].min(0)-.004;hi=x[valid].max(0)+.004;size=hi-lo
 if min(size)<.25''').replace('local=mul(r,R(side(r,18)));dev=side(r,18)','dev=side(r,18);local=mul(r,R(dev))')
open('motion.py','w').write(s)
