import { cameraModel } from "./camera-projection.js";
import { CAMERA_CHANNELS, LidarColors } from "./lidar-colors.js";

let running;
const yieldToQueue = () => new Promise(resolve => setTimeout(resolve, 0));

self.onmessage = ({ data }) => {
  running?.abort();
  if (data.type === "cancel") return;
  running = new AbortController();
  const { signal } = running;
  colorFrame(data, signal).catch(error => {
    if (signal.aborted || error.name === "AbortError") return;
    self.postMessage({ job: data.job, failed: true });
  });
};

async function colorFrame({ job, sceneToken, frame, initialPositions }, signal) {
  const base = `/api/scenes/${encodeURIComponent(sceneToken)}/frames/${frame.frame_index}`;
  const cameraRequests = CAMERA_CHANNELS.flatMap(channel => {
    if (!frame.camera_channels.includes(channel)) return [];
    const model = cameraModel(frame, channel);
    if (!model) return [];
    const image = fetch(`${base}/camera/${channel}`, { signal })
      .then(response => response.ok ? response.blob() : null)
      .catch(() => null);
    return [{ channel, model, image }];
  });

  // Color the same XYZ samples used by RGB, orthographic views, and draft fitting.
  const positions = initialPositions;
  const fullSweep = false;

  const colorizer = new LidarColors(positions);
  const usedChannels = [];
  if (cameraRequests.length && positions.length && typeof OffscreenCanvas !== "undefined") {
    const canvas = new OffscreenCanvas(1, 1);
    const context = canvas.getContext("2d", { willReadFrequently: true });
    for (const { channel, model, image } of cameraRequests) {
      await yieldToQueue();
      signal.throwIfAborted();
      const blob = await image;
      if (!blob || !context) continue;
      let bitmap;
      try {
        bitmap = await createImageBitmap(blob);
        signal.throwIfAborted();
        canvas.width = bitmap.width;
        canvas.height = bitmap.height;
        context.drawImage(bitmap, 0, 0);
        colorizer.addCamera(model, context.getImageData(0, 0, bitmap.width, bitmap.height));
        usedChannels.push(channel);
      } catch (error) {
        if (error.name === "AbortError") throw error;
      } finally {
        bitmap?.close();
      }
    }
  }
  signal.throwIfAborted();
  const { colors, coverage } = colorizer;
  const complete = fullSweep && usedChannels.length === cameraRequests.length;
  self.postMessage({ job, positions, colors, coverage, usedChannels, complete }, [positions.buffer, colors.buffer]);
}
