from io_data import *
from assistant3d import *
s=mini()['scene-0916']
t=s['truth'][BUS]
def cloud(i):
 b=t[i][0];p=local(s['frames'][i],DATA,b,5);return p,half(b)
if __name__=='__main__':
 for i in range(16,26):
  p,h=cloud(i);x,y,z=p.T
  c=p[(x>h[0]-.45)&(x<h[0]+.65)&(abs(y)<h[1]+.03)&(abs(z)<h[2]-.15)]
  print(i,len(c),np.sum(c[:,0]>h[0]),np.round(np.percentile(c[:,0]-h[0],[5,50,95,100]),3) if len(c) else [])
  if i==21:print(np.round(c[c[:,0]>h[0]],2))
