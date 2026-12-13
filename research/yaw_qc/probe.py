from lines import *
def roi(k,i):
 c=cases[int(k)-1];sc=ds[c['scene']];g=sc['truth'][c['track']][i][0];p=local(sc['frames'][i],DATA,g,3);h=half(g)
 return p[(abs(p)<=h).all(1)&(p[:,2]>-h[2]+.18)],g
if __name__=='__main__':
 for k,ran in [('01',range(12,23)),('05',range(15)),('06',range(16,29)),('07',range(12,21)),('04',range(21,32))]:
  for i in ran:
   p,g=roi(k,i);h=half(g)
   if len(p)<5:continue
   if k=='06':
    r=p[(p[:,2]>.1)&(p[:,2]<.59)]
    e,b=np.linalg.eigh(np.cov(r[:,:2].T));print(k,i,len(r),round(e[-1]/e[0],1),round(np.degrees(np.arctan2(*b[:,1][::-1]))%180-90,1));continue
   score,d,span,axis=line(p,h);print(k,i,len(p),round(np.degrees(yaw(g[2]))+d,1),round(score),span,axis)
