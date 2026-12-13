from lab import *
cases=load('roster.json');raw={r['name']:r for r in load_scene_sensor_records(rgb,scene_names=sorted(set(c['scene'] for c in cases)))}
from n1_02b.config import load_config
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from n1_02b.server import create_server
import tempfile,sys
home=Path(__file__).resolve().parent
assert Path.cwd()==home
tmp=Path(tempfile.mkdtemp(dir=home,prefix='session-'))
cfg=load_config(host='127.0.0.1',port=0,db_path=tmp/'labels.sqlite3',data_root=rgb.resolve(),sample_dir=tmp/'sample',allowed_ingest_roots=(rgb.resolve(),tmp))
st=StudioStore(cfg.db_path);svc=StudioService(st,cfg)
st.insert_batch(batch_id='lidar-qc',name='LiDAR · Phạm vi điểm đo',source_type='nuscenes',source_path='offline')
names=['Xe tải trắng','Bus NUS','SUV đen vào cua','Xe đổi hướng','Xe bị che','Người đi bộ · 1094','Sedan bạc đi qua','Toyota dừng lại']
data=load('labels.json');rows=list(csv.DictReader(open('quality.csv')))
dest=tmp if 'start' in sys.argv else home/'exports'
dest.mkdir(exist_ok=True)
for c,name in zip(cases,names):
 id=c['id'];k='qc-'+id;tid='obj-'+id
 rs=[r for r in rows if r['case']==id];f0=rs[0]['frame'];f1=rs[-1]['frame']
 st.insert_scene_with_frames(scene_token=k,batch_id='lidar-qc',name=f'{id} · {name} · F{f0}–{f1}',description=c['scene']+' · Mốc kiểm hình học độc lập',dataroot=str(rgb.resolve()),frames=raw[c['scene']]['frames'])
 st.update_scene_fields(k,auto_interpolate=False)
 def base():return dict(base_revision=st.get_scene(k).revision,role='admin',actor='offline-qc',track_id=tid)
 if id=='05':
  a,b=(4,5) if id=='05' else (17,17)
 for j,(i,label) in enumerate(data[id].items()):
  svc.upsert_box(k,dict(**base(),frame_index=int(i),frame='global',nuscenes_category=c['cat'],**label,auto_extrapolate=False,attributes={'qa_origin':'scan QC, see quality.csv for heading source','independent_human_review':False}))
  if j==0 and id=='05':
   svc.apply_track_op(k,dict(**base(),op='mark_absence',start_frame=a,end_frame=b,reason='outside',note='Mất quan sát sau vật cản'))
 svc=StudioService(StudioStore(cfg.db_path),cfg)
 doc=svc.export_scene(k,fmt='standard')[0]
 by={str(f['frame_index']):f['boxes'][0] for f in doc['frames'] if f['boxes']}
 assert set(by)==set(data[id]),(k,set(by)-set(data[id]))
 for i,x in by.items():
  assert x['source']=='keyframe' and x['track_id']==tid and x['visibility']==data[id][i]['visibility']
  for attr in ('center_xyz','size_wlh','rotation_wxyz'):assert np.allclose(x[attr],data[id][i][attr])
 for r in rs:
  i=int(r['frame']);f=svc.get_frame(k,i,include_points=False)
  if r['state']=='outside':assert any(x['track_id']==tid and x['reason']=='outside' for x in f['frame_absences'])
  if r['state'] in ['outside','insufficient']:assert not f['boxes'],(id,i)
 dump(dest/(k+'.json'),doc)
 print(k,len(by),flush=True)
if 'start' in sys.argv:
 srv=create_server(cfg,quiet=True);assert srv.server_port!=58942
 print('http://127.0.0.1:%d/studio.html#/'%srv.server_port,flush=True)
 try:srv.serve_forever()
 finally:srv.server_close()
