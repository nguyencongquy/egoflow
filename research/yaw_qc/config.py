from probe import *
for k,key in [('06','155047a77309452a908e6c96ddd60b55')]:
 c=cases[int(k)-1];c.update(scene='scene-1094',track=key,cat=next(iter(ds['scene-1094']['truth'][key].values()))[1])
if __name__=='__main__':
 from walk import measure
 for k in ['04','06']:
  c=cases[int(k)-1];sc=ds[c['scene']];print(c['cat'])
  for i,a in sc['truth'][c['track']].items():
   if a[3]<15:continue
   p,g=roi(k,i);b=measure(sc,c['track'],i) if k=='06' else line(p,half(g))
   print(i,a[2],a[3],np.ptp(p,0).round(2),round(np.degrees(yaw(g[2]))),b if k=='04' or not b else (b[0].round(1),round(b[1]%180),round(b[2],1)))
