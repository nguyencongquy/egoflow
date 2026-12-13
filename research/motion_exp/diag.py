from io_data import *
from assistant3d import *
import motion
ds=mini()
for d in load('../bench_yaw/checked.json'):
 if d['task']!='I' or d['case'] not in ['02','04','08']:continue
 b=d['box'];f=ds[load('../yaw_qc/roster.json')[int(d['case'])-1]['scene']]['frames'][d['frame']]
 p=local(f,DATA,b,12);p[:,2]+=b[0][2];w,l,h=b[1];p=p[(abs(p[:,0])<l/2+6.5)&(abs(p[:,1])<w/2+6.5)]
 print(d['case'],d['frame'],round(b[0][2]-h/2,2),motion.ground(p),np.round(np.quantile(p[:,2],[.05,.15,.4]),2))
