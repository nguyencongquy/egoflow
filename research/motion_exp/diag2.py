from io_data import *
from assistant3d import *
import motion
ds=mini()
for d in load('checked.json'):
 if d['task']!='I' or d['pass_both']!=0:continue
 b=next(x['box'] for x in load('../bench_yaw/checked.json') if x['task']=='I' and x['case']==d['case'] and x['frame']==d['frame']);f=ds[load('../yaw_qc/roster.json')[int(d['case'])-1]['scene']]['frames'][d['frame']]
 p=local(f,DATA,b,13);p[:,2]+=b[0][2];w,l,h=b[1];p=p[(abs(p[:,0])<l/2+6.5)&(abs(p[:,1])<w/2+6.5)]
 u=motion.ground(p,b[0][2]-.28*h)
 if u is None:continue
 z=p[:,2]-p[:,0]*u[0]-p[:,1]*u[1]-u[2]
 p[:,2]-=b[0][2];world=mul(p,rot(b[2]).T)+b[0]
 def mask(box):return (abs(mul(world-box[0],rot(box[2])))<=half(box)).all(1)
 m=mask(d['box']);g=mask(load('cloud.json')[d['case']+'-'+str(d['frame'])]['g'])
 print(d['case'],d['frame'],np.round(u,2),'lost',np.round(np.c_[p,z][g&~m][:4],2),'extra',np.round(np.c_[p,z][m&~g][:4],2))
