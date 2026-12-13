"""Geometry-only contrast, no claim about UI or human time."""
import json,math
from pathlib import Path
import numpy as np
from cvat_fixture import sensor_frame
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1]
def main():
    refs=json.loads((ROOT/"scratch/reviewer-reference.json").read_text())
    maps=json.loads((ROOT/"pilot/sensor-manifest.json").read_text())
    out=[]
    for task in maps:
        first=task["frames"][0]; later=task["frames"][4]
        a,b=[x["channels"]["LIDAR_TOP"] for x in (first,later)]
        earlier=sensor_frame(a); current=sensor_frame(b)
        truth=refs[task["task_id"]]["frames"]
        start=truth[str(first["frame"])]["obj-A"]; target=truth[str(later["frame"])]["obj-A"]
        box=np.r_[start["center_xyz"],1]
        uncompensated=(current@np.linalg.inv(earlier)@box)[:3]
        q0=Rotation.from_quat(start["rotation_wxyz"],scalar_first=True)
        rel=Rotation.from_matrix((current@np.linalg.inv(earlier))[:3,:3])
        qref=Rotation.from_quat(target["rotation_wxyz"],scalar_first=True)
        signed=lambda q:abs((q.as_euler("ZYX",degrees=True)[0]-qref.as_euler("ZYX",degrees=True)[0]+180)%360-180)
        out.append(dict(task=task["task_id"],second_frame=later["frame"],source_kind="simulated",
           compensated_xyz_error_m=math.dist(box[:3],target["center_xyz"]),
           uncompensated_xyz_error_m=math.dist(uncompensated,target["center_xyz"]),
           compensated_yaw_error_deg=signed(q0),uncompensated_yaw_error_deg=signed(rel*q0),
           blank_preview_geometry=None,is_measured_human_time=False,human_superiority_claim_allowed=False))
    (ROOT/"results/preview-geometry.json").write_text(json.dumps(out,indent=2)+"\n")
if __name__=="__main__": main()
