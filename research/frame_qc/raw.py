from io_data import *
from assistant3d import *
import csv,itertools
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
cases=load('../manifests/roster.json')[8:]
boxes=load('../labels/labels.json')
ds=mini()
def get(k,i):
 c=cases[int(k)-1];f=ds[c['scene']]['frames'][i];b=boxes[k][str(i)];g=[b[z] for z in ('center_xyz','size_wlh','rotation_wxyz')]
 return local(f,DATA,g,3),half(g),g
def ground(p,h):
 a=p[(np.max(abs(p[:,:2])-h[:2],axis=1)<1.9)&(np.max(abs(p[:,:2])-h[:2],axis=1)>.14)&(abs(p[:,2]+h[2])<.40)]
 if len(a)<15:return np.array([0.,0.,-h[2]]),0
 u=least_squares(lambda u:a[:,0]*u[0]+a[:,1]*u[1]+u[2]-a[:,2],[0,0,np.median(a[:,2])],loss='soft_l1',f_scale=.025,bounds=([-.09,-.09,-h[2]-.4],[.09,.09,-h[2]+.4])).x
 return u,len(a)
def height(p,u): return p[:,2]-p[:,0]*u[0]-p[:,1]*u[1]-u[2]
def seed(k,i):
 p,h,g=get(k,i);u,n=ground(p,h)
 a=p[(abs(p)<=h).all(1)]
 r=a[height(a,u)>.065]
 return p,h,g,u,n,r
if __name__=='__main__':
 for k,seq in boxes.items():
  for j in seq:
   p,h,g,u,n,r=seed(k,int(j))
   print(k,j,len(r),' '.join(str(round(float(x),2)) for x in np.ptp(r,0)),round(float(h[2]+u[2]),2))
