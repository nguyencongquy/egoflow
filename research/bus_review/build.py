from points import *
from n1_02b.nuscenes_mini import load_scene_sensor_records
from n1_02b.config import load_config
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from n1_02b.server import create_server
import tempfile,sys,csv,itertools
from geometry import _score
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
here=Path(__file__).resolve().parent
rgb=(DATA.parent/'nuscenes-mini-rgb').resolve()
source=load_scene_sensor_records(rgb,scene_names=['scene-0916'])[0]
tmp=Path(tempfile.mkdtemp(dir=here))
cfg=load_config(host='127.0.0.1',port=0,db_path=tmp/'bus.sqlite3',data_root=rgb,sample_dir=tmp/'samples',allowed_ingest_roots=(rgb,tmp))
st=StudioStore(cfg.db_path)
svc=StudioService(st,cfg)
st.insert_batch(batch_id='bus-review',name='Kiểm hộp bus',source_type='nuscenes',source_path='offline')
key='nus-bus'
st.insert_scene_with_frames(scene_token=key,batch_id='bus-review',name='Bus NUS · F20–23 · 4 mốc kiểm hình học',description='Điều chỉnh theo scan, không phải kết quả Auto',dataroot=str(rgb),frames=source['frames'])
off={20:(0,0,0),21:(.21,-.07,0),22:(.21,-.07,0),23:(0,-.02,0)}
def adjusted(i):
 b=t[i][0];return (tuple(np.array(b[0])+rot(b[2]).dot(off[i])),*b[1:])
def save(i,b):
 svc.upsert_box(key,dict(base_revision=st.get_scene(key).revision,role='admin',actor='offline',visibility='partial',frame_index=i,track_id='NUS-01',frame='global',nuscenes_category='vehicle.bus.rigid',**ref_row(b),auto_extrapolate=False))
for i in [20,23]:save(i,t[i][0])
auto={b.frame_index:geometry(b) for b in st.list_track_boxes(key,'NUS-01')}
for i in [23,21,22]:save(i,adjusted(i))
svc=StudioService(StudioStore(cfg.db_path),cfg)
e=svc.export_scene(key,fmt='standard')[0]
boxes={f['frame_index']:f['boxes'][0] for f in e['frames'] if f['boxes']}
assert sorted(boxes)==list(off) and all(b['source']=='keyframe' and b['track_id']=='NUS-01' for b in boxes.values())
for i in boxes:assert np.allclose(boxes[i]['center_xyz'],adjusted(i)[0])
if 'serve' in sys.argv:
 srv=create_server(cfg,quiet=True);assert srv.server_port!=58942
 print('http://127.0.0.1:%d/studio.html#/scenes/nus-bus'%srv.server_port,flush=True)
 try:srv.serve_forever()
 finally:srv.server_close()
 sys.exit()
dump(here/'bus-standard.json',e)
fig,axs=plt.subplots(4,4,figsize=(16,9))
report=[]
for j,i in enumerate(off):
 p,h=cloud(i);b=t[i][0];c=adjusted(i);q=auto[i]
 incl=lambda d:(np.abs(p-d)<=h).all(axis=1)
 orig=incl([0,0,0]); new=incl(off[i]); old=incl(rot(b[2]).T.dot(np.subtract(q[0],b[0]))) if np.allclose(q[2],b[2]) else (abs(mul(mul(p,rot(b[2]).T)+b[0]-q[0],rot(q[2])))<=half(q)).all(axis=1)
 assert not (orig&~new).any()
 xp=(p[:,0]>h[0])&(p[:,0]<h[0]+.4)&(abs(p[:,1])<=h[1])&(abs(p[:,2])<h[2]-.15)
 r=dict(frame=i,reference=int(orig.sum()),originalStudio=int(old.sum()),corrected=int(new.sum()),lost_vs_ref=int(sum(orig&~new)),lost_vs_auto=int(sum(old&~new)),front=int(xp.sum()),max_cm=round(float((p[xp,0]-h[0]).max(initial=0)*100),1),offset=off[i],iou_gt=round(_score(c,b).iou_3d,4));report.append(r);print(r)
 for k,(u,v) in enumerate([(0,1),(0,2)]):
  ax=axs[j,k];ax.set_facecolor('#0e1e30');ax.scatter(p[:,u],p[:,v],s=3,color='#697d95');ax.scatter(p[orig,u],p[orig,v],s=4,color='#e9eff7');ax.scatter(p[new&~orig,u],p[new&~orig,v],s=12,color='#ffad32')
  for d,col,style in [(np.zeros(3),'#ff7373','--'),(off[i],'#45f8c9','-')]:
   ax.add_patch(plt.Rectangle((d[u]-h[u],d[v]-h[v]),h[u]*2,h[v]*2,fill=False,color=col,ls=style,lw=1))
  ax.set(xlim=(-7,7.4),ylim=(-2.4,2.4),xticks=[],yticks=[]);ax.set_aspect('equal');ax.set_title(f'F{i} · '+('Trên' if k==0 else 'Bên')+f' · {orig.sum()} → {new.sum()}')
 for k,cam in enumerate(['CAM_BACK','CAM_BACK_RIGHT']):
  ax=axs[j,2+k];cf=source['frames'][i]['cameras'][cam];ax.imshow(Image.open(rgb/cf['filename']))
  def project(x):
   x=mul(x,rot(b[2]).T)+b[0]
   for name in ['ego_pose','calibrated_sensor']:
    tr=cf[name];x=mul(x-tr['translation'],rot(tr['rotation']))
   y=mul(x,np.array(cf['calibrated_sensor']['camera_intrinsic']).T)
   return y[:,:2]/y[:,2,None]
  v=project(np.array(list(itertools.product([-1,1],repeat=3)))*h+off[i])
  for n,x in enumerate(v):
   for mask in [1,2,4]:
    if not n&mask:ax.plot(*np.array([x,v[n+mask]]).T,color='#45f8c9',lw=1)
  ax.scatter(*project(p[new&~orig]).T,s=5,c='#ffad32');ax.set_xlim(0,1600);ax.set_ylim(900,0);ax.axis('off');ax.set_title(cam)
fig.suptitle('Bus NUS • Xanh: hộp chỉnh riêng từng khung   /   Đỏ: hộp tham chiếu   /   Cam: điểm thu thêm   /   Xám: ngoài hộp',fontsize=14)
fig.tight_layout();fig.savefig('bus.png',dpi=105);dump('counts.json',report)
