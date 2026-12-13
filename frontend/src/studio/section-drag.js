// Coordinates are relative to the box center, with screen Y pointing up.
export function sectionTarget(x, y, halfWidth, halfHeight, reach = 10) {
  const dx = Math.abs(x) - halfWidth, dy = Math.abs(y) - halfHeight;
  if (dx > reach || dy > reach) return null;
  // Reserve a movable center even when zoomed out on a pedestrian.
  const nearX = dx >= -Math.min(reach, halfWidth * .45);
  const nearY = dy >= -Math.min(reach, halfHeight * .45);
  const sx = nearX ? Math.sign(x) : 0, sy = nearY ? Math.sign(y) : 0;
  const cursor = sx && sy ? (sx * sy > 0 ? "nesw-resize" : "nwse-resize")
    : sx ? "ew-resize" : sy ? "ns-resize" : "move";
  return {sx, sy, cursor};
}

// Local axes are length, width, height. In front view the horizontal axis is reversed.
export function dragSection(size, offset, u, v, horizontal, target, dx, dy) {
  const dims = [...size], next = [...offset];
  const resizing = target.sx || target.sy;
  for (const [axis, sign, distance] of [
    [u, target.sx * horizontal, dx * horizontal], [v, target.sy, dy],
  ]) {
    if (!resizing) next[axis] += distance;
    else if (sign) {
      dims[axis] = Math.max(.05, Math.min(40, size[axis] + sign * distance));
      // Move the center by half the actual change to anchor the opposite face.
      next[axis] += sign * (dims[axis] - size[axis]) / 2;
    }
  }
  return {dims, next};
}

// Keep space for the rotation handle and dimension labels. Use the initial
// size throughout an edit so resizing one face never moves the opposite face.
export function sectionScale(width, height, spanX, spanY) {
  return Math.min(width * .66 / spanX, height * .56 / spanY);
}

// The same local point must stay under the pointer before and after zooming.
export function zoomSection(zoom, pan, factor, x = 0, y = 0) {
  const level = Math.max(.35, Math.min(6, zoom * factor));
  const ratio = level / zoom;
  return { level, pan: [x + (pan[0] - x) * ratio, y + (pan[1] - y) * ratio] };
}
