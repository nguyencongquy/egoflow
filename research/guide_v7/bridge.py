from v7 import state,interval,fit_anchor
from v6 import predict_unseen,update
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
    kept=[];states={}
    for v in items:
        if v.source!='interpolated' or len(v.source_anchors)!=2:
            kept.append(v);continue
        l,r=v.source_anchors
        p=cloud(scene,frames,v.frame_index,geom(v))
        if (l,r) not in states:
            states[l,r]=state(anchors[l],anchors[r],(frames[r].timestamp_us-frames[l].timestamp_us)/1e6,cloud(scene,frames,l,anchors[l]),cloud(scene,frames,r,anchors[r]),v.nuscenes_category)
        x,s=interval(geom(v),p,anchors[l],anchors[r],v.nuscenes_category,states[l,r],(frames[v.frame_index].timestamp_us-frames[l].timestamp_us)/1e6)
        if s!='scan' or support(x,p).sum()<6:
            delete.append(v.frame_index)
            continue
        kept.append(replace(v,center_xyz=tuple(map(float,x[0])),size_wlh=tuple(map(float,x[1])),rotation_wxyz=tuple(map(float,x[2])),attributes={**v.attributes,'v7_scan_fit':True}))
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
    if not token.startswith('v7-'):raise ValueError('control')
    if d['op']=='fit':
        b=svc._parse_box_geometry({**d['geometry'],'frame':'lidar'},f,default_size=(1,1,1))
        x,reason=fit_anchor(b,cloud(scene,fs,i,b),d['cat'])
        if reason!='Xem bản fit':return dict(reason=reason)
        c,q=box_global_to_lidar(x[0],x[2],f.lidar_calib,f.lidar_ego_pose)
        return dict(reason=reason,center_lidar_xyz=c,size_wlh=x[1],rotation_lidar_wxyz=q,yaw_lidar_deg=math.degrees(yaw_from_quat(q)),shift=delta(b,x)[0])
    tid=d['track']
    a=[b for b in svc.store.list_track_boxes(token,tid) if b.source=='keyframe']
    b=next(b for b in a if b.frame_index==i)
    stop=min([windows[token]['end']]+[z.frame_index-1 for z in a if z.frame_index>i]+[z.start_frame-1 for z in svc.store.list_absence_intervals(token,track_id=tid) if z.end_frame>=i])
    if d['op']=='review':
        from review import review
        prev=max((z.frame_index for z in a if z.frame_index<i),default=None)
        if prev is None or any(z.start_frame<i and z.end_frame>prev for z in svc.store.list_absence_intervals(token,track_id=tid)):
            return dict(r=i,reason='Cần hai mốc trong đoạn liên tục.',elapsed=0)
        boxes={z.frame_index:geom(z) for z in svc.store.list_track_boxes(token,tid) if prev<=z.frame_index<=i}
        j=review(prev,i,boxes,lambda j,x:cloud(scene,fs,j,x))
        if j is None:return dict(r=i,reason='Chưa chọn được khung đủ căn cứ. Kiểm thủ công.',elapsed=0)
        return dict(r=j,reason=f'Kiểm lại F{j} trước khi thêm mốc',elapsed=0)
    if i>=stop:return dict(r=i,reason='Hết đoạn hoặc đã có mốc kế',elapsed=0)
    clock=lambda j:fs[j].timestamp_us/1e6
    if d['op'] in ('forecast','track'):
        floor=max([-1]+[z.end_frame for z in svc.store.list_absence_intervals(token,track_id=tid) if z.end_frame<i])
        prev=max((z for z in a if floor<z.frame_index<i),key=lambda z:z.frame_index,default=None)
        if prev is None:return dict(r=i,reason='Cần hai mốc trước cùng đoạn. ',elapsed=0)
        j=prev.frame_index
        u,v,cat=geom(prev),geom(b),b.nuscenes_category
        S=state(u,v,clock(i)-clock(j),cloud(scene,fs,j,u),cloud(scene,fs,i,v),cat)
        if d['op']=='forecast':
            parts=[]
            for r in range(i+1,min(i+4,stop)+1):
                x=predict_unseen(u,v,S,clock(r)-clock(i),cat)
                parts.append(f"F{r} ΔXY ({x[0][0]-v[0][0]:+.2f}, {x[0][1]-v[0][1]:+.2f}) m")
            return dict(r=i,reason='Dự báo global từ F%d, chưa dùng scan mới · '%i+' · '.join(parts),elapsed=0)
        r=i+1
        x,status=update(u,v,S,clock(r)-clock(i),cat,cloud(scene,fs,r,v))
        if status!='scan':return dict(r=i,reason='Scan chưa đủ căn cứ. ',elapsed=0)
        frame=fs[r]
        c,q=box_global_to_lidar(x[0],x[2],frame.lidar_calib,frame.lidar_ego_pose)
        return dict(r=r,reason='Bám theo scan V6',elapsed=clock(r)-clock(i),hint=dict(center_lidar_xyz=c,size_wlh=x[1],rotation_lidar_wxyz=q,yaw_lidar_deg=math.degrees(yaw_from_quat(q))))
    from policy import guide as standard
    r,why,t=(guide if d.get("reverse") else standard)(geom(b),b.nuscenes_category,i,stop,clock,lambda j,x:cloud(scene,fs,j,x))
    ans=dict(r=r,reason=why,elapsed=clock(r)-clock(i))
    if r>i and t[r-i-1]['box']:
        x=t[r-i-1]['box'];frame=fs[r]
        c,q=box_global_to_lidar(x[0],x[2],frame.lidar_calib,frame.lidar_ego_pose)
        ans['hint']=dict(center_lidar_xyz=c,size_wlh=x[1],rotation_lidar_wxyz=q,yaw_lidar_deg=math.degrees(yaw_from_quat(q)))
    return ans
