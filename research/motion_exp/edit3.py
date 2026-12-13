s=open('v2.py').read().replace('def ground(p):','def ground(p,ceiling):').replace('(p[:,2]<1.6)','(p[:,2]<ceiling+.25)').replace('u=u[(np.linalg.norm(u[:,:2],axis=1)<.12)]','u=u[(np.linalg.norm(u[:,:2],axis=1)<.12)&(u[:,2]<ceiling)]').replace('u=ground(p)','u=ground(p,c[2]-.28*h)').replace('z>.09','z>.107').replace('if speed<.18 or','if speed<.18 or')
s=s.replace(' distance=t if ped', ''' if speed>1.6 and abs(w)>.07 and not ped:
  tau=4.
 distance=t if ped''').replace('theta=w*(-math.expm1(-t))','theta=w*(-math.expm1(-t)) if speed<1.6 else w*min(t,1.75)')
s=s.replace(' if not ped and not truck:\n  # Merge',''' if bus:
  # Align the long side before excluding gaps between strips.
  tube=(abs(p[:,1])<w/2+.42)&(abs(p[:,0])<l/2+.72)
  if tube.sum()>=50 and np.ptp(p[tube,0])>.8*l:
   m=tube;r=p[m];mid=(r.min(0)+r.max(0))/2
 if not ped and not truck and not bus:
  # Merge''')
s=s.replace('if not ped:\n  close','if not ped and not bus:\n  close').replace('not truck and len(r)>80','not truck and not bus and len(r)>80')
open('motion.py','w').write(s)
