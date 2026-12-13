import { Quaternion, Vector3 } from "../vendor/three/three.module.js";
import { sectionTarget, dragSection } from "./section-drag.js";

// Capture just one gesture. All distances refer to the initial box, never the
// last preview, so a missed animation frame cannot introduce cumulative drift.
export function bindSectionInput(canvas, studio, geometry, render) {
  const { box, size, offset, u, v, horizontal, scale, toWorld } = geometry;
  const { width, height, center, handle, paint, preview, restore } = render;
  const editable = () => box && studio._isEditable() && !studio.savingBox;
  function pick(event) {
    if (event.button === 1 || event.button === 2) return { kind: "pan", cursor: "grab" };
    if (canvas.orbit) return { kind: "orbit", cursor: "grab" };
    if (!editable()) return { kind: "pan", cursor: "grab" };
    const x = event.offsetX - width / 2;
    const y = height / 2 - event.offsetY;
    const reach = event.pointerType === "touch" ? 16 : 10;
    if (event.shiftKey || (handle && Math.hypot(x - handle.x, y - handle.y) <= reach)) {
      return { kind: "turn", cursor: "crosshair", angle: Math.atan2(y - center.y, x - center.x) };
    }
    const hit = sectionTarget(x - center.x, y - center.y, (size[u] * scale) / 2, (size[v] * scale) / 2, reach);
    return hit ? { ...hit, kind: hit.sx || hit.sy ? "resize" : "move" } : { kind: "pan", cursor: "grab" };
  }

  let hover;
  function highlight(target) {
    if (target?.kind === hover?.kind && target?.sx === hover?.sx && target?.sy === hover?.sy) return;
    hover = target;
    canvas.style.cursor = target?.cursor || "grab";
    if (box && !canvas.orbit) paint(offset, size, 0, target);
  }
  canvas.onpointerleave = () => {
    if (!studio.cancelSectionGesture) highlight(null);
  };
  canvas.onpointermove = (event) => {
    if (!event.buttons && !studio.cancelSectionGesture) highlight(pick(event));
  };
  canvas.onpointerdown = (start) => {
    if (!start.isPrimary || ![0, 1, 2].includes(start.button) || studio.cancelSectionGesture) return;
    start.preventDefault();
    canvas.focus({ preventScroll: true });
    const target = pick(start);
    const startX = start.offsetX,
      startY = start.offsetY;
    const editing = !["pan", "orbit"].includes(target.kind);
    const precision = start.altKey ? 0.2 : 1;
    const initialPan = canvas.pan;
    const rotation = canvas.rotation.clone();
    if (editing || canvas.orbit) studio.stopPlay();
    canvas.setPointerCapture(start.pointerId);
    canvas.style.cursor = editing ? target.cursor : "grabbing";
    const life = new AbortController();
    const { signal } = life;
    let pending;
    let moved = false;
    function apply(event) {
      const dx = event.clientX - start.clientX;
      const dy = event.clientY - start.clientY;
      if (!moved && Math.hypot(dx, dy) < 2) return;
      moved = true;
      if (target.kind === "pan") {
        canvas.pan = [initialPan[0] + dx, initialPan[1] + dy];
        canvas.redraw?.();
        return;
      }
      if (target.kind === "orbit") {
        const qx = new Quaternion().setFromAxisAngle(
          new Vector3(1, 0, 0),
          (dy * Math.PI) / Math.max(height, 100),
        );
        const qy = new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), (dx * 2 * Math.PI) / width);
        canvas.rotation.copy(qy).multiply(qx).multiply(rotation).normalize();
        canvas.redraw?.();
        return;
      }
      if (!editable() || studio._selectedFrameBox() !== box) return;
      let yaw = 0;
      let dims = size,
        next = offset;
      if (target.kind === "turn") {
        const a = Math.atan2(height / 2 - startY - dy - center.y, startX - width / 2 + dx - center.x);
        const delta = a - target.angle;
        yaw =
          precision *
          (start.shiftKey ? (-dx * 2 * Math.PI) / width : Math.atan2(Math.sin(delta), Math.cos(delta)));
      } else {
        ({ next, dims } = dragSection(
          size,
          offset,
          u,
          v,
          horizontal,
          target,
          (precision * dx) / scale,
          (-precision * dy) / scale,
        ));
      }
      const draft = {
        ...box,
        center_lidar_xyz: new Vector3(...next).applyMatrix4(toWorld).toArray(),
        size_wlh: [dims[1], dims[0], dims[2]],
        yaw_lidar_deg: yaw
          ? ((((box.yaw_lidar_deg + (yaw * 180) / Math.PI) % 360) + 540) % 360) - 180
          : box.yaw_lidar_deg,
      };
      preview(next, dims, yaw, { ...target, precision, dragging: true });
      return draft;
    }
    function end(event) {
      if (event && event.pointerId !== start.pointerId) return;
      cancelAnimationFrame(pending);
      life.abort();
      studio.cancelSectionGesture = null;
      if (canvas.hasPointerCapture(start.pointerId)) canvas.releasePointerCapture(start.pointerId);
      const draft = event && apply(event);
      if (!event && !editing) {
        canvas.pan = initialPan;
        canvas.rotation.copy(rotation);
      }
      canvas.style.cursor = "";
      const changed = (a, b) => a.some((n, i) => Math.abs(n - b[i]) > 1e-8);
      if (
        draft &&
        (changed(draft.center_lidar_xyz, box.center_lidar_xyz) ||
          changed(draft.size_wlh, box.size_wlh) ||
          draft.yaw_lidar_deg !== box.yaw_lidar_deg)
      ) {
        studio._editDraftGeometry(draft);
      } else {
        if (editing && moved) restore();
        canvas.redraw?.();
      }
    }
    const cancel = () => end();
    studio.cancelSectionGesture = cancel;
    canvas.addEventListener(
      "pointermove",
      (event) => {
        if (event.pointerId !== start.pointerId) return;
        cancelAnimationFrame(pending);
        pending = requestAnimationFrame(() => {
          const draft = apply(event);
          if (draft) studio._showLiveSection(draft);
        });
      },
      { signal },
    );
    canvas.addEventListener("pointerup", end, { signal });
    canvas.addEventListener("pointercancel", cancel, { signal });
    canvas.addEventListener("lostpointercapture", cancel, { signal });
    window.addEventListener("blur", cancel, { signal });
  };
}
