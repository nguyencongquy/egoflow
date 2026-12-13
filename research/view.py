from io_data import *
from assistant3d import *
from n1_02b.nuscenes_mini import load_scene_sensor_records
import csv,itertools
from PIL import Image
ds=mini(); rgb=DATA.parent/'nuscenes-mini-rgb'
cases=load('manifests/roster.json')[8:]
raw={r['name']:r for r in load_scene_sensor_records(rgb,scene_names=sorted(set(c['scene'] for c in cases)))}
d={(x['id'],int(x['frame']),x['arm']):x for x in csv.DictReader(open('results/frames.csv')) if x['seed']=='clean'}
def corners(b):
 return mul(np.array(list(itertools.product([-1,1],repeat=3)))*half(b),rot(b[2]).T)+b[0]
def loc(p,b):return mul(p-b[0],rot(b[2]))
def proj(p,c):
 for k in ['ego_pose','calibrated_sensor']:
  t=c[k];p=mul(p-t['translation'],rot(t['rotation']))
 p=mul(p,np.array(t['camera_intrinsic']).T)
 return [[round(x/z),round(y/z)] if z>.1 else None for x,y,z in p]
def digest(path):
 path=path.resolve();hashes[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
hashes={};data={};ref={};checks=[]
for c in cases:
 id=c['id'];sc=ds[c['scene']];t=sc['truth'][c['track']];data[id]=[];ref[id]={}
 for i in range(15 if id=='07' else c['a'],c['b']+1):
  f=sc['frames'][i];g=t[i][0];rawf=raw[c['scene']]['frames'][i];assert f['sample']==rawf['sample_token']
  digest(DATA/f['path']);p=local(f,DATA,g,4)
  assert support(p,g)==t[i][3]
  p=p[(np.abs(p)<half(g)+[3,3,1]).all(axis=1)]
  boxes={'GT':g};scores={}
  for arm in ['A','B','BZ','bounded','extendedCV']:
   if (id,i,arm) in d:
    x=d[id,i,arm];boxes[arm]=json.loads(x['draft']);scores[arm]=[round(float(x['xyz']),3),round(float(x['iou']),3),round(float(x['yaw']),1),json.loads(x['info']).get('reason','')]
  ref[id][i]=ref_row(g);cams={}
  for name,cam in rawf['cameras'].items():
   path=rgb/cam['filename'];digest(path)
   assert Image.open(path).size==(cam['width'],cam['height'])
   xy=proj(np.array([g[0]]),cam)[0]
   cams[name]=dict(src='../../work/nuscenes-mini-rgb/'+cam['filename'],delta=round((cam['timestamp_us']-f['lidar_ts'])/1000),xy=xy,lines={a:proj(corners(b),cam) for a,b in boxes.items()})
  assert len(cams)==6
  best=min(cams,key=lambda n:abs(cams[n]['xy'][0]-800) if cams[n]['xy'] else 1e8)
  data[id].append(dict(f=i,scene=c['scene'],tid=c['track'][:8],pts=t[i][3],p=p.round(3).tolist(),cams=cams,best=best,score=scores,lines={a:loc(corners(b),g).round(3).tolist() for a,b in boxes.items()}))
  checks.append([id,i,best,t[i][3],t[i][2],f['sample'],'PENDING'])
dump('manifests/evidence-sha.json',hashes);dump('manifests/reviewer-only.json',ref)
with open('results/review.csv','w') as fd:
 w=csv.writer(fd);w.writerow('case frame camera GT_points bin token human'.split());w.writerows(checks)
Path('DEMO_OFFLINE_VI.html').write_text(Path('viewer.tpl').read_text().replace('DATA_HERE',json.dumps(data,separators=(',',':'))))
