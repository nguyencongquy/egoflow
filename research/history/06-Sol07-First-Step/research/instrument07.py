"""Build auditable registration from the frozen reference without modifying it."""
from pathlib import Path
from hashlib import sha256
from io_data import ROOT

def generate():
    original=(ROOT/"reference/lidar_tracking.py").read_text()
    start=original.index("def register_box(")
    end=original.index("\n\n@dataclass\nclass OnlineTrack",start)
    src=original[start:end]
    edits=[
        ("def register_box(", "def register_box("),
        ("fitting=False):","fitting=False, audit=None, corridor=False):"),
        ("    roi=points[",'''    dx=points[:,0]-base[0]
    dy=points[:,1]-base[1]
    crop=dx*dx+dy*dy<=radius**2
    if corridor:
        for c in priors[1:]:
            crop |= (points[:,0]-c[0])**2+(points[:,1]-c[1])**2<=radius**2
    if audit is not None:
        audit.update(raw=len(points),crop_xy=int(crop.sum()),radius=radius,priors=np.asarray(priors).tolist())
    roi=points['''),
        ("((points[:,0]-base[0])**2+(points[:,1]-base[1])**2<=radius**2)", "crop"),
        ("    if len(roi)<12:", "    if audit is not None:\n        audit['after_height']=len(roi)\n    if len(roi)<12:"),
        ("    bests=np.argsort(costs)[:5]","    bests=np.argsort(costs)[:5]"),
        ("    finalists=np.argsort(cost)[:16].tolist()",'''    finalists=np.argsort(cost)[:16].tolist()
    if audit is not None:
        audit.update(coarse=coarse_xy,coarse_yaw=coarse_y,coarse_cost=costs,
                     finalists_coarse=bests,xy=pos,yaw=ang,cost=cost,support=support,shortlist=finalists,
                     used_roi=roi.tolist())
'''),
        ("    psi=float(ang[best]-yaw)","    if audit is not None:\n        audit['winner']=best\n    psi=float(ang[best]-yaw)")
    ]
    for a,b in edits:
        assert a in src,a
        src=src.replace(a,b,1)
    (ROOT/"candidate/registration07.py").write_text(
        f'"""Instrumented reference registration. Frozen source SHA-256 {sha256(original.encode()).hexdigest()}."""\n'
        "import numpy as np\nimport math\nfrom scipy.spatial import cKDTree\n"
        "from lidar_tracking import pose, yaw_from_quat, relative_xy, DEG\n\n"+src+"\n")

if __name__=="__main__":
    generate()
