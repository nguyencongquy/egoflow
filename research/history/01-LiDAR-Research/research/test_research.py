import math
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from candidate import tracking
from common import ROOT, load, restore_frames, sensor_pose, xyz_box
from n1_02b.contract import AnchorBox, box_lidar_to_global, quat_from_yaw, wrap_angle_rad, yaw_from_quat
from n1_02b.independent_scorer import score_box_pair
from research_experimental.lidar_tracking import OnlineTrack, plane_ground, pose, pure_tail, reliable_dimensions


class ResearchTests(TestCase):
    def setUp(self):
        self.box={"center_xyz": (0.,0.,1.2),"size_wlh":(2.,4.,1.6),"rotation_wxyz":quat_from_yaw(.02)}

    def test_global_round_trip_with_recorded_calibration(self):
        data=load(os.environ.get("EGOFLOW_TEST_MANIFEST",ROOT/"results/manifest.json"))
        frame=restore_frames(data["frames"]["clean-scene-0916"])[10]
        r,t=sensor_pose(frame)
        x=(15.,-9.,2.)
        c,q=box_lidar_to_global(x,(1.,0.,0.,0.),frame.lidar_calib,frame.lidar_ego_pose)
        self.assertLess(math.dist(r.apply(x)+t,c),1e-9)
        self.assertLess(math.dist(r.inv().apply(np.asarray(c)-t),x),1e-9)
        self.assertAlmostEqual(score_box_pair(self.box,pose(self.box,yaw_offset=2*math.pi)).iou_3d,1.0)

    def test_yaw_wraparound_and_pure_future_limit(self):
        from types import SimpleNamespace
        a=AnchorBox("s",0,"0",0,"vehicle",(0.,0.,1.),(2.,4.,2.),quat_from_yaw(math.radians(179)))
        b=AnchorBox("s",4,"4",2_000_000,"vehicle",(-3.,0.,1.),(2.,4.,2.),quat_from_yaw(math.radians(-179)))
        frames=[SimpleNamespace(frame_index=i,timestamp_us=2_000_000+(i-4)*500_000) for i in range(5,14)]
        result=pure_tail([a,b],frames,"ctrv")
        self.assertEqual(list(result),[5,6,7,8])
        self.assertAlmostEqual(math.degrees(wrap_angle_rad(yaw_from_quat(result[5]["rotation_wxyz"])-yaw_from_quat(b.rotation_wxyz))),.5)
        self.assertEqual(a.center_xyz,(0.,0.,1.))

    def test_known_gap_cuts_sensor_access(self):
        frames=restore_frames(load(os.environ.get("EGOFLOW_TEST_MANIFEST",ROOT/"results/manifest.json"))["frames"]["clean-scene-0916"])
        f=frames[0]
        a=AnchorBox(f.scene_token,0,f.sample_token,f.timestamp_us,"v",**self.box)
        seen=[]
        def no_points(path,frame):
            seen.append(frame.frame_index)
            return None
        with patch("candidate.scan",side_effect=no_points):
            result=tracking([a],frames,Path("/tmp"),[1,2,3,4],blocked={2})
        self.assertEqual(seen,[0,1])
        for k in (2,3,4):
            self.assertEqual(result[k]["reason"],"known_track_boundary")
            self.assertNotIn("center_xyz",result[k])

    def test_sparse_scan_does_not_mutate_anchor(self):
        state=OnlineTrack(self.box,0)
        state.init_scan(np.empty((0,3)))
        got,ok,reason,_,_=state.step(np.empty((0,3)),np.zeros(3),500_000)
        self.assertFalse(ok)
        self.assertEqual(reason,"sensor_sparse")
        self.assertEqual(got,self.box)

    def test_ground_preserves_height_rotation_and_abstains_when_over_cap(self):
        grid=np.array([(x,y,.52+.05*x) for x in np.linspace(-4,4,45) for y in np.linspace(-3,3,31)])
        body=np.array([(x,y,1.0+.1*x) for x in np.linspace(-1.8,1.8,18) for y in np.linspace(-.8,.8,9)])
        observations=np.concatenate([grid,body])
        got,ok,_=plane_ground(self.box,observations,cap=.22)
        self.assertTrue(ok)
        self.assertAlmostEqual(got["center_xyz"][2],1.32,delta=.05)
        self.assertEqual(got["size_wlh"],self.box["size_wlh"])
        self.assertEqual(got["rotation_wxyz"],self.box["rotation_wxyz"])
        self.assertFalse(plane_ground(self.box,observations+np.array([0.,0.,.13]),cap=.22)[1])

    def test_dimension_rejects_articulated_and_robust_to_one_short_anchor(self):
        from types import SimpleNamespace
        anchors=[SimpleNamespace(size_wlh=wlh) for wlh in ((2,2.4,1.6),(2,4.01,1.6),(2,4.0,1.6))]
        got,acceptable,_=reliable_dimensions(anchors,self.box,"vehicle.car")
        self.assertTrue(acceptable)
        self.assertAlmostEqual(got["size_wlh"][1],4.005)
        self.assertFalse(reliable_dimensions(anchors,self.box,"vehicle.bus.bendy")[1])
