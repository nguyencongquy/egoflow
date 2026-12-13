from pathlib import Path
import tempfile,json,sys
import bridge
from n1_02b.nuscenes_mini import load_scene_sensor_records
from n1_02b.config import load_config
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from n1_02b.server import create_server
def read(p):return json.loads(Path(p).read_text())
rgb=Path('../../../work/nuscenes-mini-rgb').resolve()
cases=read('../yaw_qc/roster.json')
labels=read('../yaw_qc/labels.json')
raw={r['name']:r for r in load_scene_sensor_records(rgb,scene_names=sorted(set(c['scene'] for c in cases)))}
tmp=Path(tempfile.mkdtemp(dir=Path.cwd(),prefix='pilot-'))
cfg=load_config(host='127.0.0.1',port=0,db_path=tmp/'labels.sqlite3',data_root=rgb,sample_dir=tmp/'sample',allowed_ingest_roots=(rgb,tmp))
st=StudioStore(cfg.db_path);svc=StudioService(st,cfg)
st.insert_batch(batch_id='pilot',name='EgoFlow V7 · Offline',source_type='nuscenes',source_path='offline')
names=['Xe tải','Bus NUS','SUV vào cua','Xe đổi tốc','Che khuất','Người đi bộ','Sedan','Toyota']
for arm in ('v7','control','v7-blank'):
 for c,name in zip(cases,names):
  k=c['id'];s=arm+'-'+k
  bridge.windows[s]=dict(start=c['a'],end=c['b'],kind='test' if '--test' in sys.argv else 'unverified')
  st.insert_scene_with_frames(scene_token=s,batch_id='pilot',name=f"{arm} · {k} {name} · F{c['a']}–F{c['b']}",description='Bản sao thử. Không dùng để phát hành.',dataroot=str(rgb),frames=raw[c['scene']]['frames'])
  st.update_scene_fields(s,status='in_labeling',assignee='offline',auto_interpolate=True)
  if arm!='v7-blank':
   svc.upsert_box(s,dict(base_revision=st.get_scene(s).revision,role='admin',actor='offline',track_id='obj-'+k,frame_index=c['a'],frame='global',nuscenes_category=c['cat'],**labels[k][str(c['a'])],auto_extrapolate=False))
   if k=='05':
    svc.apply_track_op(s,dict(base_revision=st.get_scene(s).revision,role='admin',actor='offline',track_id='obj-'+k,op='mark_absence',start_frame=4,end_frame=5,reason='outside'))
(tmp/'windows.json').write_text(json.dumps(bridge.windows))
srv=create_server(cfg,quiet=True);assert srv.server_port not in (58942,56504,57218)
url='http://127.0.0.1:%d/studio.html#/'%srv.server_port
print(url, tmp,flush=True)
try:srv.serve_forever()
finally:srv.server_close()
