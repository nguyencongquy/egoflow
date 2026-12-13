const names = ["dài", "rộng", "cao"];
const ink = "#102033",
  white = "#ecfaff",
  accent = "#54efda";

export function drawHandles(ctx, { corners, center, depth, u, v, horizontal, dims, scale, focus }) {
  const handles = corners.map((p, i) => ({ p, i })).filter(({ i }) => !(i & (1 << depth)));
  const moving = focus?.kind === "move";
  const resizing = focus?.kind === "resize";
  ctx.save();
  ctx.beginPath();
  for (const index of [0, 1 << u, (1 << u) | (1 << v), 1 << v]) {
    const p = corners[index];
    ctx.lineTo(p.x, -p.y);
  }
  ctx.closePath();
  ctx.fillStyle = moving ? "#4de8d720" : "#71cff50b";
  ctx.fill();
  if (moving) {
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  const grip = (x, y, w, h, active) => {
    ctx.fillStyle = active ? accent : white;
    ctx.strokeStyle = ink;
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.roundRect(x - w / 2, y - h / 2, w, h, 2);
    ctx.fill();
    ctx.stroke();
  };
  for (const { p: a, i } of handles) {
    const sx = (i & (1 << u) ? 1 : -1) * horizontal;
    const sy = i & (1 << v) ? 1 : -1;
    for (const axis of [u, v]) {
      if (i & (1 << axis)) continue;
      const b = corners[i | (1 << axis)];
      const active = resizing && (axis === u ? focus.sy === sy && !focus.sx : focus.sx === sx && !focus.sy);
      if (active) {
        ctx.strokeStyle = accent;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(a.x, -a.y);
        ctx.lineTo(b.x, -b.y);
        ctx.stroke();
      }
      if (dims[axis] * scale < 34) continue;
      const long = active ? 21 : 16;
      grip((a.x + b.x) / 2, -(a.y + b.y) / 2, axis === u ? long : 6, axis === u ? 6 : long, active);
    }
  }
  for (const { p, i } of handles) {
    const active =
      resizing && focus.sx === (i & (1 << u) ? 1 : -1) * horizontal && focus.sy === (i & (1 << v) ? 1 : -1);
    const side = active ? 13 : Math.min(10, Math.max(5, Math.min(dims[u], dims[v]) * scale * 0.28));
    grip(p.x, -p.y, side, side, active);
  }
  let handle = null;
  if (depth === 2) {
    const compact = ctx.canvas.clientHeight < 135;
    const side = corners[1 << (compact ? u : v)].clone().lerp(corners[(1 << v) | (1 << u)], 0.5);
    handle = side.clone().addScaledVector(side.clone().sub(center).normalize(), 22);
    ctx.strokeStyle = white;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(side.x, -side.y);
    ctx.lineTo(handle.x, -handle.y);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(handle.x, -handle.y, focus?.kind === "turn" ? 8 : 6, 0, Math.PI * 2);
    ctx.fillStyle = focus?.kind === "turn" ? accent : ink;
    ctx.fill();
    ctx.stroke();
  }
  ctx.restore();
  return handle;
}

export function drawSectionLabel(
  ctx,
  { width, height, u, v, dims, delta, offset, angle, horizontal, focus, corners, handle, orbit, editable },
) {
  if (height < 135 && !focus?.dragging) return;
  ctx.save();
  ctx.translate(-width / 2, -height / 2);
  ctx.font = '500 11px "Be Vietnam Pro", system-ui';
  ctx.textBaseline = "middle";
  // Keep the active grips visible when the image is panned or zoomed.
  const grips = handle ? [...corners, handle] : corners;
  function label(text, y, active = false) {
    const w = Math.ceil(ctx.measureText(text).width) + 14;
    if (w > width - 12) return;
    const x = [6, width - w - 6].find(left => !grips.some(p =>
      Math.abs(height / 2 - p.y - y - 10) < 19 &&
      p.x + width / 2 > left - 8 && p.x + width / 2 < left + w + 8));
    if (x === undefined) return;
    ctx.fillStyle = active ? accent : "#06111edb";
    ctx.beginPath();
    ctx.roundRect(x, y, w, 20, 5);
    ctx.fill();
    ctx.fillStyle = active ? ink : white;
    ctx.fillText(text, x + 7, y + 10);
  }
  const precise = focus?.precision === 0.2 ? " · ⅕" : "";
  const shift = (axis, sign) => ((delta[axis] - offset[axis]) * sign).toFixed(2);
  let hint = orbit ? "Xoay 360°" : "Chỉ xem";
  if (focus?.kind === "move")
    hint = focus.dragging ? `Dịch  ${shift(u, horizontal)} / ${shift(v, 1)} m` : "Di chuyển hộp";
  if (focus?.kind === "resize") {
    const dimensions = [focus.sx && dims[u].toFixed(2), focus.sy && dims[v].toFixed(2)];
    hint = focus.dragging ? dimensions.filter(Boolean).join(" × ") + " m"
      : "Chỉnh " + [focus.sx && names[u], focus.sy && names[v]].filter(Boolean).join(" + ");
  }
  if (focus?.kind === "turn") hint = `Xoay ${angle.toFixed(1)}°`;
  if (focus?.kind === "pan") hint = "Dịch góc nhìn";
  if (focus || orbit || !editable) label(hint + precise, 5, Boolean(focus && focus.kind !== "pan"));
  const size =
    names[u][0].toUpperCase() +
    names[u].slice(1) +
    ` ${dims[u].toFixed(2)} × ${names[v]} ${dims[v].toFixed(2)} m`;
  const yawText = v === 1 ? ` · ${angle.toFixed(1)}°` : "";
  if (height >= 135 && !(focus?.dragging && focus.kind === "resize"))
    label(width > ctx.measureText(size + yawText).width + 36 ? size + yawText : size, height - 25);
  ctx.restore();
}
