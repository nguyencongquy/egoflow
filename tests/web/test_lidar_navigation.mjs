import test from "node:test";
import assert from "node:assert/strict";
import { Vector3 } from "../../frontend/src/vendor/three/three.module.js";
import { LidarNavigation } from "../../frontend/src/studio/lidar-navigation.js";

function setup() {
  const canvas = new EventTarget();
  canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 800, height: 400 });
  canvas.setPointerCapture = () => {};
  let picks = 0;
  const nav = new LidarNavigation(
    canvas,
    () => {},
    () => picks++,
  );
  nav.aspect = 2;
  nav.update(16);
  function pointer(type, x, y, button = 0) {
    canvas.dispatchEvent(
      Object.assign(new Event(type), { pointerId: 1, isPrimary: true, button, clientX: x, clientY: y }),
    );
    nav.update(16);
  }
  function project(point) {
    const p = point.clone().project(nav.camera);
    return [(1 + p.x) * 400, (1 - p.y) * 200];
  }
  return { nav, pointer, project, picks: () => picks };
}

test("perspective foreground follows a left drag on both screen axes", () => {
  for (const [dx, dy] of [
    [60, 0],
    [-60, 0],
    [0, 45],
    [0, -45],
  ]) {
    const { nav, pointer, project, picks } = setup();
    const near = nav.target.clone().lerp(nav.camera.position, 0.22);
    pointer("pointerdown", 400, 200);
    pointer("pointermove", 400 + dx, 200 + dy);
    pointer("pointerup", 400 + dx, 200 + dy);
    const [x, y] = project(near);
    if (dx) assert.ok((x - 400) * dx > 0);
    if (dy) assert.ok((y - 200) * dy > 0);
    assert.equal(picks(), 0);
    nav.dispose();
  }
});

test("right and middle pan keep the grabbed ground point under the cursor", () => {
  for (const preset of ["perspective", "top"])
    for (const button of [1, 2]) {
      const { nav, pointer, project, picks } = setup();
      nav.setPreset(preset);
      nav.update(16);
      const point = nav.target.clone().add(new Vector3(1, 2, 0));
      const [x, y] = project(point);
      pointer("pointerdown", x, y, button);
      pointer("pointermove", x + 20, y - 12, button);
      pointer("pointerup", x + 50, y - 18, button);
      const [endX, endY] = project(point);
      assert.ok(Math.abs(endX - x - 50) < 1e-6);
      assert.ok(Math.abs(endY - y + 18) < 1e-6);
      assert.equal(picks(), 0);
      nav.dispose();
    }
});

test("click jitter selects only once, vertical lock and cancel work", () => {
  const { nav, pointer, picks } = setup();
  const elevation = nav.elevation;
  nav.freeOrbit = false;
  pointer("pointerdown", 400, 200);
  pointer("pointerup", 402, 201);
  pointer("pointerdown", 400, 200);
  pointer("pointermove", 401, 250);
  pointer("pointercancel", 401, 250);
  pointer("pointerup", 401, 250);
  assert.equal(picks(), 1);
  assert.equal(nav.elevation, elevation);
  nav.dispose();
});
