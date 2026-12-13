from raw import *
import sys
choices=[]
for name,sc in ds.items():
 for key,seq in sc['truth'].items():
  if key in [c['track'] for c in cases]:continue
  for i,a in seq.items():
   if i+4 not in seq or a[1]!='vehicle.car':continue
   s=[seq[j] for j in range(i,i+5)]
   if min(r[3] for r in s)<25:continue
   x=np.array([r[0][0][:2] for r in s]);v=np.linalg.norm(np.diff(x,axis=0),axis=1)*1e6/np.diff([sc['frames'][j]['ts'] for j in range(i,i+5)])
   if v[:2].mean()<2.0 or v[:2].mean()-v[-2:].mean()<.65:continue
   choices.append((min(r[3] for r in s),name,key,i,v))
seen=set()
for n,name,key,i,v in sorted(choices,reverse=True):
 if key not in seen:print(n,name,key,i,v.round(1));seen.add(key)
