import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import { performance } from "node:perf_hooks";
const { fitLidarBox } = await import(pathToFileURL(process.argv[2]));
for await (const line of createInterface({input: process.stdin})) {
  const { box, samples, neighbors } = JSON.parse(line);
  const start = performance.now();
  const fit = fitLidarBox(box, samples, neighbors, false);
  const fitMs = performance.now() - start;
  const groundStart = performance.now();
  const ground = fitLidarBox(box, samples, neighbors, true);
  console.log(JSON.stringify({fit, ground, fitMs, groundMs: performance.now() - groundStart}));
}
