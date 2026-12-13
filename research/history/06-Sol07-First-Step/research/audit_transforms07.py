"""Compare the inherited reader with explicit homogeneous frame composition."""
import warnings
import numpy as np
from scipy.spatial.transform import Rotation
from adaptive04 import read_scan
from io_data import ROOT, dump, mini
from sensors07 import SweepIndex

def main():
    timeline=SweepIndex()
    mini_scenes=mini()
    scans=[(timeline.root,f) for f in timeline.packet.values()]
    scans.extend((scene["root"],frame) for scene in mini_scenes.values() for frame in scene["frames"])
    max_delta=0.
    warn=0
    for root,f in scans:
        with warnings.catch_warnings(record=True) as logged:
            warnings.simplefilter("always", RuntimeWarning)
            actual=read_scan(root,f)
        warn+=len(logged)
        assert actual is not None and np.isfinite(actual).all(),f["path"]
        c,e=f["calib"],f["ego"]
        points=np.asarray(np.fromfile(ROOT/root/f["path"],dtype="<f4").reshape(-1,5)[::1024,:3],dtype="float64")
        points=points[np.isfinite(points).all(axis=1)]
        ref=points
        for pose in (c,e):
            r=Rotation.from_quat(pose["rotation"],scalar_first=True).as_matrix()
            ref=np.einsum("ij,nj->ni",r,ref)+pose["translation"]
        candidate=actual[::1024]
        assert len(candidate)==len(ref),f["path"]
        if len(candidate): max_delta=max(max_delta,float(np.max(np.abs(candidate-ref))))
    assert max_delta<1e-8
    dump(ROOT/"results/transform-verification.json",dict(scan_inputs=len(scans),runtime_warnings=warn,
         nonfinite_outputs=0,independent_sample_stride=1024,max_abs_delta_m=max_delta))

if __name__=="__main__":
    main()
