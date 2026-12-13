"""Apply offline registration to an isolated Studio standard export. Never read GT."""
import argparse,json
from pathlib import Path
from n1_02b.nuscenes_mini import load_scene_sensor_records
from assistant3d import *
ap=argparse.ArgumentParser()
ap.add_argument('export');ap.add_argument('scene');ap.add_argument('track');args=ap.parse_args()
e=json.loads(Path(args.export).read_text())
root=Path('../../work/nuscenes-mini-rgb').resolve()
frames=load_scene_sensor_records(root,scene_names=[args.scene])[0]['frames']
def geo(x):return tuple(x[k] for k in ('center_xyz','size_wlh','rotation_wxyz'))
def rec(i):
 f=frames[i];return dict(path=f['lidar_filename'],calib=f['lidar_calib'],ego=f['lidar_ego_pose'])
boxes={}
for f in e['frames']:
 i=f['frame_index'];assert frames[i]['sample_token']==f['sample_token']
 for x in f['boxes']:
  if x['track_id']==args.track:boxes[i]=x
assert boxes
anchors=sorted(i for i,x in boxes.items() if x['source']=='keyframe')
for a,b in zip(anchors,anchors[1:]):
 if any(x['track_id']==args.track and x['start_frame']<=b and x['end_frame']>=a for x in e['absence_intervals']):continue
 for i in range(a+1,b):
  if i not in boxes or boxes[i]['source']!='interpolated' or boxes[i]['is_reviewed']:continue
  j=a if i-a<=b-i else b
  x=template(rec(j),root,geo(boxes[j]))
  bb,bc,inf=fit(rec(i),root,geo(boxes[i]),x)
  print(json.dumps(dict(track=args.track,frame=i,original=geo(boxes[i]),B=bb,BZ=bc,evidence=inf,status='DRAFT_ONLY')))
