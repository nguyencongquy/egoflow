from raw import *
import sys
choices=[]
for name,sc in ds.items():
 for key,seq in sc['truth'].items():
  if key in [c['track'] for c in cases]:continue
  for i,a in seq.items():
   if i+8 not in seq or a[1]!='vehicle.car':continue
   s=[seq[j] for j in range(i,i+9)]
   if min(r[3] for r in s)<85:continue
   x=np.array([r[0][0][:2] for r in s]);v=np.linalg.norm(np.diff(x,axis=0),axis=1)*2
   if v[:3].mean()<2.0 or v[:3].mean()-v[-3:].mean()<1.4:continue
   choices.append((min(r[3] for r in s),name,key,i,v))
seen=set()
for n,name,key,i,v in sorted(choices,reverse=True):
 if key not in seen:print(n,name,key,i,v.round(1));seen.add(key)
