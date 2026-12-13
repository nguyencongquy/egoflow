from io_data import *
from n1_02b.config import load_config
from n1_02b.service import StudioService,_fallback_cluster_lidar_proposals
from n1_02b.server import create_server
from n1_02b.store import StudioStore
from n1_02b.nuscenes_mini import load_scene_sensor_records
import sys,tempfile,csv
rgb=(DATA.parent/'nuscenes-mini-rgb').resolve()
cases=load('manifests/roster.json')[8:]
raw={r['name']:r for r in load_scene_sensor_records(rgb,scene_names=sorted(set(c['scene'] for c in cases)))}
arm=sys.argv[1]
assert arm in ('A','B')
from n1_02b import service
assert Path(service.__file__).resolve().is_relative_to(ROOT/arm)
server='serve' in sys.argv
tmp=Path(tempfile.mkdtemp(dir=ROOT/'cache',prefix=arm))
cfg=load_config(host='127.0.0.1',port=0,db_path=tmp/'fixture.sqlite3',data_root=rgb,sample_dir=tmp/'sample',allowed_ingest_roots=(rgb,tmp))
st=StudioStore(cfg.db_path)
st.insert_batch(batch_id='offline',name='LiDAR · Thực hành',source_type='nuscenes',source_path='offline')
names=['Xe tải đứng yên','Bus NUS','Xe vào cua','Xe giảm tốc','Mất quan sát','Người đi bộ','Dự báo từ F19','Nội suy 16 bước']
for c,title in zip(cases,names):
 src=raw[c['scene']];key='lab-'+c['id']
 st.insert_scene_with_frames(scene_token=key,batch_id='offline',name=c['id']+' · '+title,description=c['scene'],dataroot=str(rgb),frames=src['frames'])
 assert not st.list_boxes(key)
if server:
 s=create_server(cfg,quiet=True); assert s.server_port!=58942
 print('http://127.0.0.1:%s/studio.html#/scenes/lab-02'%s.server_port,flush=True)
 try:s.serve_forever()
 finally:s.server_close()
 sys.exit()
ds=mini();s=StudioService(st,cfg);results={}
draft={(x['id'],int(x['frame'])):json.loads(x['draft']) for x in csv.DictReader(open('results/frames.csv')) if x['seed']=='clean' and (x['arm']=='A' and x['task']=='I' or x['arm']=='bounded')}
for c in cases:
 id=c['id'];k='lab-'+id;t=ds[c['scene']]['truth'][c['track']];a,b=c['a'],c['b']
 def rev():return dict(base_revision=st.get_scene(k).revision,role='admin',actor='fixture')
 def save(i):
  s.upsert_box(k,dict(**rev(),frame_index=i,track_id='lab',frame='global',nuscenes_category=c['cat'],**ref_row(t[i][0]),auto_extrapolate=id=='07'))
 def labels():return {x.frame_index:x for x in st.list_track_boxes(k,'lab')}
 f=st.list_frames(k)[a];p=_fallback_cluster_lidar_proposals(f,rgb/ds[c['scene']]['frames'][a]['path'],[])
 r=results[id]=dict(proposals=[ref_row(geometry(x)) for x in p['proposals']],diag=p['diagnostics'])
 for i in ([15,17,19] if id=='07' else [a,b]):save(i)
 r['frames']=list(labels());r['mode']=st.get_scene(k).curve_mode
 r['diff']={i:math.dist(x.center_xyz,draft[id,i][0]) for i,x in labels().items() if (id,i) in draft}
 print(id,r['frames'],r['mode'],max(r['diff'].values(),default=0))
 if id=='05':
  def mark():s.apply_track_op(k,dict(**rev(),track_id='lab',op='mark_absence',start_frame=4,end_frame=5,reason='outside'))
  mark();assert not {4,5}&set(labels())
  s.undo(k,rev());assert {4,5}<=set(labels())
  mark();save(9)
  st=StudioStore(cfg.db_path);s=StudioService(st,cfg)
  r['reloaded']=list(labels());assert 9 in labels() and not {4,5}&set(labels())
  data=s.export_scene(k,fmt='audit')[0];dump('results/export'+arm+'.json',data)
  save(2);r["with_boundary"]=list(labels());assert set([0,1,2,9,10,11,12,13])==set(labels())
  ex=s.export_scene(k,fmt="standard")[0];dump("results/standard"+arm+".json",ex)
  print('outside',r['reloaded'],list(data)[:12])
dump('results/studio'+arm+'.json',results)
