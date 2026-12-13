"""Generate local CVAT 3D data archives. Does not call any CVAT service."""
import argparse,json,hashlib
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT.parent.parent/"work/nuscenes-mini-rgb"

def transform(value):
    m=np.eye(4)
    m[:3,:3]=Rotation.from_quat(value["rotation"],scalar_first=True).as_matrix()
    m[:3,3]=value["translation"]
    return m

def sensor_frame(sensor):
    return transform(sensor["pose"])@transform(sensor["calibration"])

def pcd(array):
    points=np.asarray(array,dtype="<f4")
    assert points.ndim==2 and points.shape[1]==3 and np.isfinite(points).all()
    n=len(points)
    header=("VERSION .7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
            f"WIDTH {n}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {n}\nDATA binary\n")
    return header.encode()+points.tobytes()

def calibration(global_from_camera,global_from_task,k):
    return dict(format="cvat-image-meta",version=1,camera={"intrinsic_matrix":k},
                extrinsic_matrix=(np.linalg.inv(global_from_camera)@global_from_task)[:3,:].tolist())

def synthetic(path):
    import base64
    img=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lO0AAAAASUVORK5CYII=")
    points=np.array([[0.,0.,5.],[1.,1.,5.],[-1.,1.,5.],[1.,-1.,5.],[-1.,-1.,5.]])
    k=[[1.,0.,.5],[0.,1.,.5],[0.,0.,1.]]
    with ZipFile(path,"w",ZIP_DEFLATED) as z:
        for i in range(2):
            stem=f"{i:05}"
            z.writestr(f"data/{stem}/{stem}.pcd",pcd(points))
            for c in range(6):
                name=f"data/{stem}/camera_{c}.png"
                shift=np.eye(4)
                shift[0,3]=.1*c+.05*i
                z.writestr(name,img)
                z.writestr(name+".json",json.dumps(calibration(shift,np.eye(4),k)))
    expected=calibration(np.eye(4),np.eye(4),k)
    center=[0.,0.,5.]
    return dict(frames=2,cameras=12,geometry_center_task_xyz=center,
        expected_camera0_frame0_pixel=[.5,.5],calibration=expected,known_box_wlh=[1.8,4.4,1.6])

def real(task,path):
    items=next(t["frames"] for t in json.loads((ROOT/"pilot/sensor-manifest.json").read_text()) if t["task_id"]==task)
    g=np.eye(4)
    g[:3,3]=sensor_frame(items[0]["channels"]["LIDAR_TOP"])[:3,3]
    to_task=np.linalg.inv(g)
    rows=[]
    with ZipFile(path,"w",ZIP_DEFLATED,compresslevel=4) as z:
        for i,item in enumerate(items):
            stem=f"{i:05}"
            channels=item["channels"];lidar=channels["LIDAR_TOP"]
            l=sensor_frame(lidar)
            raw=np.fromfile(DATA/lidar["path"],dtype="<f4").reshape(-1,5)
            p=raw[:,:3];p=p[np.isfinite(p).all(axis=1)]
            matrix=to_task@l
            task_pts=np.einsum("ij,nj->ni",matrix[:3,:3],p)+matrix[:3,3]
            z.writestr(f"data/{stem}/{stem}.pcd",pcd(task_pts))
            error=0.
            cam_times={}
            for name,val in sorted(channels.items()):
                if name=="LIDAR_TOP": continue
                camera=sensor_frame(val)
                file=f"data/{stem}/{name}.jpg"
                z.write(DATA/val["path"],file)
                meta=calibration(camera,g,val["calibration"]["camera_intrinsic"])
                z.writestr(file+".json",json.dumps(meta))
                # Compare direct LiDAR->camera with task-normalized point cloud->camera.
                direct=np.linalg.inv(camera)@l
                global_cam=np.array(meta["extrinsic_matrix"])
                xyz=np.einsum("ij,nj->ni",direct[:3,:3],p[::4096])+direct[:3,3]
                p3=task_pts[::4096].astype(np.float32)
                check=np.einsum("ij,nj->ni",global_cam[:3,:3],p3)+global_cam[:3,3]
                error=max(error,float(np.max(abs(check-xyz))))
                cam_times[name]=val["timestamp_us"]
            rows.append(dict(cvat_frame=i,source_frame=item["frame"],sample_token=item["sample_token"],
              lidar_timestamp_us=lidar["timestamp_us"],camera_timestamps_us=cam_times,point_count=len(p),max_camera_xyz_error_m=error))
    return dict(task_id=task,global_from_task=g.tolist(),frames=rows)

def main():
    p=argparse.ArgumentParser();p.add_argument("--task");p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();out=a.out.resolve()
    if not out.is_relative_to(ROOT): raise ValueError("Write under study directory")
    result=real(a.task,out) if a.task else synthetic(out)
    with ZipFile(out) as z:
        assert z.testzip() is None
        result["members"]=len(z.namelist())
    result["native_import_test"]="PENDING"
    result["archive_sha256"]=hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")
if __name__=="__main__": main()
