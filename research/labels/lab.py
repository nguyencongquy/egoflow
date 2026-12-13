from io_data import *
from assistant3d import *
from n1_02b.nuscenes_mini import load_scene_sensor_records
import csv,itertools
from PIL import Image
ds=mini(); rgb=DATA.parent/'nuscenes-mini-rgb'
cases=load('../manifests/roster.json')[8:]
raw={r['name']:r for r in load_scene_sensor_records(rgb,scene_names=sorted(set(c['scene'] for c in cases)))}
def corners(b):
 return mul(np.array(list(itertools.product([-1,1],repeat=3)))*half(b),rot(b[2]).T)+b[0]
def loc(p,b):return mul(p-b[0],rot(b[2]))
def proj(p,c):
 for k in ['ego_pose','calibrated_sensor']:
  t=c[k];p=mul(p-t['translation'],rot(t['rotation']))
 p=mul(p,np.array(t['camera_intrinsic']).T)
 return [[round(x/z),round(y/z)] if z>.1 else None for x,y,z in p]
import scipy
from scipy.optimize import minimize
from PIL import ImageDraw,ImageFont
from collections import Counter
def frames():
 for c in cases:
  sc=ds[c['scene']]
  for i in range(15 if c['id']=='07' else c['a'],c['b']+1):
   a=sc['truth'][c['track']][i];g=a[0];f=sc['frames'][i];p=local(f,DATA,g,4)
   assert support(p,g)==a[3]
   yield c['id'],i,g,p,raw[c['scene']]['frames'][i],sc,c
def cams(g,fr):
 opts=[]
 for n,cf in fr['cameras'].items():
  v=proj(corners(g),cf);xy=proj(np.array([g[0]]),cf)[0]
  if not xy:continue
  a=np.array([w for w in v if w])
  if len(a)==0:continue
  x,y=a.min(0);u,z=a.max(0)
  area=max(0,min(u,1600)-max(x,0))*max(0,min(z,900)-max(y,0))
  if area:opts.append((area,n,cf,(x,y,u,z)))
 return sorted(opts,reverse=True)
def imcam(g,fr,ww,hh,num=0):
 opts=cams(g,fr)
 if len(opts)<=num:return Image.new('RGB',(ww,hh),'#192537')
 _,name,cf,(x,y,u,z)=opts[num]
 a=Image.open(rgb/cf['filename'])
 w=min(1600,max(180,(u-x)*1.35,(z-y)*ww/hh*1.25));h=w*hh/ww
 left=max(0,min(1600-w,(x+u-w)/2));top=max(0,min(900-h,(y+z-h)/2))
 a=a.crop((left,top,left+w,top+h)).resize((ww,hh))
 d=ImageDraw.Draw(a)
 for j in [-1,1]:
  for k in [-1,1]:
   m=(x if j==1 else u)-left;n=(y if k==1 else z)-top
   m*=ww/w;n*=hh/h;d.line([(m+j*7,n),(m,n),(m,n+k*7)],fill='#23ffe1',width=1)
 d.text((1,0),name[4:],fill='white',stroke_width=1,stroke_fill='black')
 return a
def panels(p,g,off,ww,hh):
 h=half(g);inside=(abs(p-off)<=h).all(1);old=(abs(p)<=h).all(1)
 img=Image.new('RGB',(ww*3,hh),'#0c1827');d=ImageDraw.Draw(img)
 for j,(u,v) in enumerate([(0,1),(0,2),(1,2)]):
  w=min((ww-5)/(2*h[u]+.86),(hh-5)/(2*h[v]+.75))
  cx=(j+.5)*ww;cy=hh*.5
  d.line((j*ww,0,j*ww,hh),fill='#536878')
  pts=(np.abs(p)<h+.5).all(1)
  for q,col in [(pts,'#6f8095'),(inside&old,'white'),(inside&~old,'orange'),(old&~inside,'red')]:
   for x,y in p[q][:,[u,v]]:
    a=cx+w*x;b=cy-w*y
    if abs(b-cy)<hh/2 and abs(a-cx)<ww/2:d.rectangle((a,b,a+1,b+1),fill=col)
  d.rectangle((cx+w*(off[u]-h[u]),cy-w*(off[v]+h[v]),cx+w*(off[u]+h[u]),cy-w*(off[v]-h[v])),outline='#14dec1')
 return img
def assess(p,g):
 h=half(g)
 # Require local spatial support from another return. Avoid ground band.
 a=p[(abs(p)<h+[.28,.23,.18]).all(1)&(p[:,2]>-h[2]+.16)]
 if len(a)<4:return np.zeros(3)
 q=a[cKDTree(a).query(a,k=2)[0][:,1]<.47]
 if len(q)<4:return np.zeros(3)
 def loss(z):
  err=np.maximum(abs(q-z)-h+.01,0)
  return (err**2).sum()+.55*z.dot(z)
 return np.round(minimize(loss,[0.,0.,0.],bounds=[(-.21,.21),(-.13,.13),(-.06,.06)]).x,2)
if __name__=='__main__':
 imgs={};proposals={}
 for id,i,g,p,fr,sc,c in frames():
  row=Image.new('RGB',(796,106),'#0c1827');row.paste(imcam(g,fr,200,106),(40,0));row.paste(panels(p,g,np.zeros(3),185,106),(240,0))
  ImageDraw.Draw(row).text((4,40),str(i));imgs.setdefault(id,[]).append(row)
  off=assess(p,g);proposals[f'{id}-{i}']=off.tolist()
 for k,rows in imgs.items():
  a=Image.new('RGB',(796,len(rows)*107))
  for j,r in enumerate(rows):a.paste(r,(0,j*107))
  a.save(k+'.jpg',quality=94)
 dump('proposals.json',proposals)
from scipy.optimize import least_squares
def ground(p,g):
 h=half(g);d=np.max(abs(p[:,:2])-h[:2],axis=1)
 a=p[(d>.15)&(d<1.9)&(abs(p[:,2]+h[2])<.37)]
 if len(a)<15:return (None,0,0,0)
 X=np.c_[a[:,:2],np.ones(len(a))]; z=a[:,2]+h[2]
 k=least_squares(lambda u:np.einsum('ij,j->i',X,u)-z,[0,0,np.median(z)],loss='soft_l1',f_scale=.025,bounds=([-.085,-.085,-.36],[.085,.085,.36])).x
 ok=abs(np.einsum('ij,j->i',X,k)-z)<.055
 return (round(float(k[2]),3),int(sum(ok)),len(set(map(tuple,a[ok,:2]>0))),round(float(np.linalg.cond(X[ok])),1) if ok.sum()>3 else 999)
