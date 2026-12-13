from pathlib import Path
import csv,json
import numpy as np
from policy import guide,suggest
import pandas as pd
from pandas.testing import assert_frame_equal
def read(name):return pd.read_csv(name+'.csv',dtype={'case':str})
a='../guide_v3/verified/'
assert Path('old.py').read_bytes()==Path(a+'policy.py').read_bytes()
assert json.load(open('cases.json'))==json.load(open(a+'cases.json'))
assert len(json.load(open('cases.json')))==60
x=read('fits'); y=read(a+'fits')
assert_frame_equal(x[['case','i','mode','before','xyz0','yaw0','iou0']],y[['case','i','mode','before','xyz0','yaw0','iou0']])
clean=x[x['mode']=='clean']
assert len(clean)==525 and clean.after.sum()==525 and clean.xyz1.max()==0 and clean.yaw1.max()<1e-4
s=read('segments');d=read('decisions')
assert len(d)==61*4 and (d.r<=d.seen).all() and (d.gap>=0).all()
assert not ((d.case=='05')&(d.l==0)&(d.r>2)).any(),d[(d.case=='05')&(d.l==0)]
for t in ['tracking','direct']:
 q=read(t)
 assert len(q[q.arm=='A'])==len(q[q.arm=='B'])
 assert (q.passed<=q.available).all()
 assert (q.passed<=q.emitted).all()
p=np.empty((0,3))
b=((0.,0.,0.),(1.,2.,1.),(1.,0.,0.,0.))
assert suggest(b,p,'vehicle.car')[0]==b
assert guide(b,'vehicle.car',0,9,float,lambda i,b:p)[0]==0
pts=np.array([[i,j,k] for i in [-1,1] for j in [-.5,.5] for k in [-.5,.5]])
assert suggest(b,pts,'vehicle.car')[0]==b
visits=[]
def fetch(i,b):
 visits.append(i)
 return pts if i==0 else p
assert guide(b,'vehicle.car',0,10,float,fetch)[0]==0
assert visits==[0,1]
print('Paired inputs, protected boxes, scoring, no empty-scan proposals, occlusion boundary OK')
