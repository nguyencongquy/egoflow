"""Local offline studio adapter. Reads only the selected annotation and raw scans."""
import json, math,time,threading
from pathlib import Path
from dataclasses import replace
from n1_02b.contract import box_global_to_lidar,yaw_from_quat
from assistant3d import scan
from proposal import guide,between,suggest,delta,support
from n1_02b.store import StudioStore

lock=threading.RLock()
windows={}
def geom(b):return b.center_xyz,b.size_wlh,b.rotation_wxyz

def cloud(scene,frames,i,b):
    f=frames[i]
    p,tree=scan(str(Path(scene.dataroot)/f.lidar_filename),tuple((tuple(p.rotation_wxyz),tuple(p.translation_xyz)) for p in [f.lidar_calib,f.lidar_ego_pose]))
    return p[sorted(tree.query_ball_point(b[0][:2],15))]

def draft(scene,frames,boxes,items,delete):
    anchors={b.frame_index:geom(b) for b in boxes if b.source=='keyframe'}
    kept=[]
    for v in items:
        if v.source!='interpolated' or len(v.source_anchors)!=2:
            kept.append(v);continue
        l,r=v.source_anchors
        p=cloud(scene,frames,v.frame_index,geom(v))
        x,s=between(geom(v),p,v.nuscenes_category,anchors[l],anchors[r])
        if s!='scan' or support(x,p).sum()<6:
            delete.append(v.frame_index)
            continue
        kept.append(replace(v,center_xyz=tuple(map(float,x[0])),size_wlh=tuple(map(float,x[1])),rotation_wxyz=tuple(map(float,x[2])),attributes={**v.attributes,'v5_scan_fit':True}))
    return kept

def call(svc,d):
    token=d['scene']
    scene=svc._require_scene(token)
    if token not in windows:raise ValueError('not a pilot')
    fs=svc.store.list_frames(token)
    i=int(d['frame']); f=fs[i]
    if i<0:raise ValueError('invalid frame')
    if d['op']=='event':
        event=d['event']
        if event not in ('start','finish','save','edit','undo','fit','guide','open','pause','resume'):raise ValueError('event')
        with lock:
            path=Path(svc.config.db_path).parent/'events.jsonl'
            row=dict(time=time.time(),scene=token,frame=i,event=event,revision=scene.revision,kind=windows[token]['kind'])
            if event=='finish':
                doc=svc.export_scene(token,fmt='standard')[0]
                name=token+'-'+str(time.time_ns())+'.json'
                (path.parent/name).write_text(json.dumps(doc))
                row['snapshot']=name
            with path.open('a') as h:h.write(json.dumps(row)+'\n')
        return {'ok':True}
    if not token.startswith('v5-'):raise ValueError('control')
    if d['op']=='fit':
        b=svc._parse_box_geometry({**d['geometry'],'frame':'lidar'},f,default_size=(1,1,1))
        x,reason=suggest(b,cloud(scene,fs,i,b),d['cat'])
        if reason!='Xem bản fit':return dict(reason=reason)
        c,q=box_global_to_lidar(x[0],x[2],f.lidar_calib,f.lidar_ego_pose)
        return dict(reason=reason,center_lidar_xyz=c,size_wlh=x[1],rotation_lidar_wxyz=q,yaw_lidar_deg=math.degrees(yaw_from_quat(q)),shift=delta(b,x)[0])
    tid=d['track']
    a=[b for b in svc.store.list_track_boxes(token,tid) if b.source=='keyframe']
    b=next(b for b in a if b.frame_index==i)
    stop=min([windows[token]['end']]+[z.frame_index-1 for z in a if z.frame_index>i]+[z.start_frame-1 for z in svc.store.list_absence_intervals(token,track_id=tid) if z.end_frame>=i])
    if i>=stop:return dict(r=i,reason='Hết đoạn hoặc đã có mốc kế',elapsed=0)
    clock=lambda j:fs[j].timestamp_us/1e6
    from policy import guide as standard
    r,why,t=(guide if d.get("reverse") else standard)(geom(b),b.nuscenes_category,i,stop,clock,lambda j,x:cloud(scene,fs,j,x))
    ans=dict(r=r,reason=why,elapsed=clock(r)-clock(i))
    if r>i and t[r-i-1]['box']:
        x=t[r-i-1]['box'];frame=fs[r]
        c,q=box_global_to_lidar(x[0],x[2],frame.lidar_calib,frame.lidar_ego_pose)
        ans['hint']=dict(center_lidar_xyz=c,size_wlh=x[1],rotation_lidar_wxyz=q,yaw_lidar_deg=math.degrees(yaw_from_quat(q)))
    return ans
