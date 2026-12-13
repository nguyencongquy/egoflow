import test from "node:test";
import assert from "node:assert/strict";
import {sectionTarget, dragSection, sectionScale, zoomSection} from "../../frontend/src/studio/section-drag.js";

const size = [4, 2, 1.6], offset = [1, -2, 3];

test("small boxes retain a move zone and distinct edge and corner cursors", () => {
  assert.equal(sectionTarget(2, 1, 6, 5).cursor, "move");
  assert.equal(sectionTarget(8, 0, 6, 5).cursor, "ew-resize");
  assert.equal(sectionTarget(0, 6, 6, 5).cursor, "ns-resize");
  assert.equal(sectionTarget(-6, 5, 6, 5).cursor, "nwse-resize");
  assert.equal(sectionTarget(6, 5, 6, 5).cursor, "nesw-resize");
  assert.equal(sectionTarget(17, 0, 6, 5), null);
});

for (const [name, u, v, horizontal] of [
  ["top", 0, 1, 1], ["front", 1, 2, -1], ["rear", 1, 2, 1], ["side", 0, 2, 1],
]) {
  test(name + " moves the center and keeps the opposite faces fixed on resize", () => {
    for (const sx of [-1, 0, 1]) for (const sy of [-1, 0, 1]) {
      const {dims, next} = dragSection(size, offset, u, v, horizontal, {sx, sy}, .5, .25);
      const depth = 3-u-v;
      assert.equal(dims[depth], size[depth]);
      assert.equal(next[depth], offset[depth]);
      for (const [axis, sign, dist] of [[u, sx*horizontal, horizontal*.5], [v, sy, .25]]) {
        assert.equal(dims[axis], size[axis] + sign*dist);
        assert.equal(next[axis], offset[axis] + (sx || sy ? (sign ? dist/2 : 0) : dist));
      }
    }
  });
}

test("resize limits use the actual dimension change when moving the center", () => {
  const {dims, next} = dragSection(size, offset, 0, 1, 1, {sx:1,sy:-1}, -10, -100);
  assert.deepEqual(dims, [.05, 40, 1.6]);
  assert.deepEqual(next, [1+(.05-4)/2, -21, 3]);
});

test("cursor zoom keeps the same local point even at limits", () => {
  for (const factor of [.01,.7,1.4,50]) {
    const {level,pan} = zoomSection(1.5,[13,-24],factor,-48,62);
    assert.ok(level >= .35 && level <= 6);
    assert.ok(Math.abs((-48-pan[0])/level - (-48-13)/1.5)<1e-8);
    assert.ok(Math.abs((62-pan[1])/level - (62+24)/1.5)<1e-8);
  }
});

test("initial fit leaves room for grips and a useful center on a small pedestrian", () => {
  for (const [w,h] of [[.68,1.76],[.72,.68],[4.55,1.9],[1.9,1.7]]) {
    const scale = sectionScale(260,180,w,h);
    assert.ok(w*scale > 34 && w*scale < 200);
    assert.ok(h*scale > 34 && h*scale < 120);
    assert.equal(sectionTarget(0,0,w*scale/2,h*scale/2,16).cursor, "move");
  }
});
