import assert from "node:assert/strict";
import test from "node:test";
import { Vector3 } from "../../frontend/src/vendor/three/three.module.js";
import { cameraModel } from "../../frontend/src/studio/camera-projection.js";
import { LidarColors } from "../../frontend/src/studio/lidar-colors.js";

const transform = (translation, rotation = [1, 0, 0, 0]) => ({ translation, rotation });
const image = (r, g, b) => ({
  width: 3, height: 3,
  data: Uint8ClampedArray.from(Array.from({ length: 9 }, () => [r, g, b, 255]).flat()),
});
const model = (cameraTranslation = [0, 0, 0]) => cameraModel({
  lidar_transforms: [transform([0, 0, 0]), transform([0, 0, 0])],
  camera_models: {
    CAM_FRONT: {
      pose: transform(cameraTranslation),
      calibration: { ...transform([0, 0, 0]), camera_intrinsic: [[2, 0, 1], [0, 2, 1], [0, 0, 1]] },
    },
  },
}, "CAM_FRONT");

test("reuses LiDAR calibration and poses at both sensor timestamps", () => {
  const k = [[200, 0, 500], [0, 200, 400], [0, 0, 1]];
  const lidar = transform([1, 0, 0]);
  const lidarPose = transform([0, 0, 2], [Math.SQRT1_2, 0, 0, Math.SQRT1_2]);
  const cameraPose = transform([0, 1, 0]);
  const cameraCalib = { ...transform([0.5, 0, 0]), camera_intrinsic: k };
  const frame = {
    lidar_transforms: [lidar, lidarPose],
    camera_models: { CAM_FRONT: { calibration: cameraCalib, pose: cameraPose } },
  };
  const projection = cameraModel(frame, "CAM_FRONT");
  const point = projection.transformPoint(2, 0, 10, new Vector3());
  // LiDAR [2,0,10] -> ego [3,0,10] -> global [0,3,12]
  // -> camera ego [0,2,12] -> camera [-0.5,2,12].
  assert.ok(point.distanceTo(new Vector3(-0.5, 2, 12)) < 1e-10);
  const [u, v] = projection.pixel(point);
  assert.ok(Math.abs(u - (500 - 100/12)) < 1e-10);
  assert.ok(Math.abs(v - (400 + 400/12)) < 1e-10);
  assert.equal(cameraModel(frame, "CAM_BACK"), null);
  assert.equal(cameraModel({ ...frame, lidar_transforms: [lidar] }, "CAM_FRONT"), null);
});

test("keeps the nearest point at a camera pixel and ignores invalid projections", () => {
  const points = new Float32Array([0, 0, 5, 0, 0, 2, 0, 0, -1, 10, 0, 2, NaN, 1, 2]);
  const copy = points.slice();
  const colors = new LidarColors(points);
  colors.addCamera(model(), image(4, 123, 19));
  assert.equal(colors.coverage, 1);
  assert.deepEqual([...colors.colors], [
    255, 255, 255, 4, 123, 19, 255, 255, 255, 255, 255, 255, 255, 255, 255,
  ]);
  assert.deepEqual(points, copy);
});

test("uses the most head-on camera and a deterministic channel tie-break", () => {
  const colors = new LidarColors(new Float32Array([0, 0, 2]));
  colors.addCamera(model([0.5, 0, 0]), image(150, 0, 0));
  colors.addCamera(model(), image(0, 120, 0));
  colors.addCamera(model(), image(0, 0, 200));
  assert.equal(colors.coverage, 1);
  assert.deepEqual([...colors.colors], [0, 120, 0]);
});
