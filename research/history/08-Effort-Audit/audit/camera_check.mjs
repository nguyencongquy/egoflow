import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const { cameraModel } = await import(pathToFileURL(process.argv[2]));
const inputs=JSON.parse(readFileSync(process.argv[3], "utf8"));
let maxPixel=0, maxXYZ=0, positive=0;
for (const {frame,channel,p,xyz,uv} of inputs) {
  const model=cameraModel(frame, channel);
  const point=model.toCamera(p);
  const pixel=model.pixel(point);
  maxXYZ=Math.max(maxXYZ,...point.toArray().map((x,i)=>Math.abs(x-xyz[i])));
  if (xyz[2] >= .15) {
    maxPixel=Math.max(maxPixel,...pixel.map((x,i)=>Math.abs(x-uv[i])));
    positive++;
  }
}
const first=inputs[0];
assert.equal(cameraModel({ ...first.frame, camera_models: {} },first.channel),null);
assert(maxXYZ<1e-8);
assert(maxPixel<1e-5);
console.log({ n:inputs.length, positive, maxPixel, maxXYZ });
