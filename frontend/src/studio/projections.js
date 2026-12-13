import { boxReadout } from "./editorState.js";
import { drawHandles, drawSectionLabel } from "./section-overlay.js";
import { getClassColor, trackName } from "./state.js";
import { Vector3, Quaternion } from "../vendor/three/three.module.js";
import { cameraModel, pose } from "./camera-projection.js";
import { sectionScale, zoomSection } from "./section-drag.js";
import { bindSectionInput } from "./section-input.js";

function overlay(ctx, model, points, box, selected, supportBox=null) {
  const inverse=supportBox && pose(supportBox.center_lidar_xyz,supportBox.rotation_lidar_wxyz).invert();
  const localPoint=new Vector3();
  for (const xyz of points) {
    const p = model.toCamera(xyz);
    if (p.z < 1) continue;
    const [x,y] = model.pixel(p);
    if(x<0||x>ctx.canvas.width||y<0||y>ctx.canvas.height)continue;
    const local=inverse && localPoint.fromArray(xyz).applyMatrix4(inverse);
    const inside=local && Math.abs(local.x)<=supportBox.size_wlh[1]/2 && Math.abs(local.y)<=supportBox.size_wlh[0]/2 &&
      Math.abs(local.z)<=supportBox.size_wlh[2]/2;
    ctx.fillStyle = inside ? "#ffca63" : p.z < 12 ? "#ffcd47bb" : "#35ecffad";
    ctx.fillRect(x,y,3,3);
  }
  if (!box) return;
  const [w,l,h] = box.size_wlh;
  const matrix = pose(box.center_lidar_xyz, box.rotation_lidar_wxyz);
  const corners = Array.from({length:8}, (_,i) => {
    const p = new Vector3(i&1 ? l/2 : -l/2, i&2 ? w/2 : -w/2, i&4 ? h/2 : -h/2);
    return model.toCamera(p.applyMatrix4(matrix).toArray());
  });
  ctx.strokeStyle = box.research_color || getClassColor(box.nuscenes_category || box.class_name);
  ctx.lineWidth = selected ? 6 : 3;
  ctx.setLineDash((box.source === "preview" || ["partial","heavy"].includes(box.visibility)) ? [12,8] : []);
  ctx.beginPath();
  for (let i=0; i<8; i++) {
    for (const bit of [1,2,4]) {
      if (i & bit) continue;
      const a = corners[i].clone(), b = corners[i|bit].clone();
      if (Math.max(a.z,b.z) < 0.1) continue;
      for (const [p,q] of [[a,b],[b,a]]) {
        if (p.z < 0.1) p.lerp(q,(0.1-p.z)/(q.z-p.z));
      }
      ctx.moveTo(...model.pixel(a));
      ctx.lineTo(...model.pixel(b));
    }
  }
  ctx.stroke();
  if (box.research_color) return;
  const center = model.toCamera(box.center_lidar_xyz);
  if (center.z > 0.1) {
    const [x,y] = model.pixel(center);
    if (x<0 || x>=ctx.canvas.width || y<0 || y>=ctx.canvas.height) return;
    const visible = corners.filter(p=>p.z>0.1).map(model.pixel);
    const xs = visible.map(p=>p[0]), ys = visible.map(p=>p[1]);
    const canvas = ctx.canvas;
    canvas.hits ??= [];
    canvas.hits.push({id:box.track_id, left:Math.min(...xs), right:Math.max(...xs),
      top:Math.min(...ys), bottom:Math.max(...ys)});
    if (selected) {
      ctx.fillStyle = ctx.strokeStyle;
      ctx.font = "bold 34px sans-serif";
      const text=trackName(box);
      const left=Math.max(4,Math.min(Math.min(...xs),canvas.width-ctx.measureText(text).width-5));
      const top=Math.max(38,Math.min(...ys)-6);
      ctx.setLineDash([]);
      ctx.lineWidth=6;
      ctx.strokeStyle="#080f18";
      ctx.strokeText(text,left,top);
      ctx.fillText(text,left,top);
    }
  }
}

const channels = ["FRONT_LEFT","FRONT","FRONT_RIGHT","BACK_LEFT","BACK","BACK_RIGHT"];
const labels = ["Front left","Front","Front right","Rear left","Rear","Rear right"];

// Store the offset as a fraction of the image so resizing the pane keeps the same crop.
function enablePan(canvas) {
  let zoom = 1, x = 0, y = 0;
  const apply = () => {
    const limit = (zoom - 1) / 2;
    x = Math.max(-limit, Math.min(limit, x));
    y = Math.max(-limit, Math.min(limit, y));
    canvas.style.transform = `translate(${100 * x}%, ${100 * y}%) scale(${zoom})`;
    canvas.style.cursor = zoom > 1 ? "grab" : "crosshair";
  };
  canvas.zoomBy = (factor, px = 0, py = 0) => {
    const next = Math.min(6, Math.max(1, zoom * factor));
    x = px + (x - px) * next / zoom;
    y = py + (y - py) * next / zoom;
    zoom = next;
    apply();
  };
  canvas.addEventListener("reset-view", () => canvas.zoomBy(1 / zoom));
  canvas.onwheel = event => {
    event.preventDefault();
    const rect = canvas.parentElement.getBoundingClientRect();
    const pixels = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? rect.height : 1);
    canvas.zoomBy(Math.exp(-pixels / 500),
      (event.clientX - rect.left) / rect.width - 0.5,
      (event.clientY - rect.top) / rect.height - 0.5);
  };
  canvas.onpointerdown = event => {
    if (event.button !== 0 || !event.isPrimary) return;
    const startX = x, startY = y;
    canvas.moved = false;
    canvas.setPointerCapture(event.pointerId);
    canvas.onpointermove = move => {
      const dx = move.clientX - event.clientX, dy = move.clientY - event.clientY;
      if (!canvas.moved && Math.hypot(dx, dy) <= 3) return;
      canvas.moved = true;
      x = startX + dx / canvas.clientWidth;
      y = startY + dy / canvas.clientHeight;
      apply();
    };
    canvas.onlostpointercapture = () => { canvas.onpointermove = null; };
  };
  apply();
}

export function renderCamera(studio, box) {
  if (!studio.frameData) return;
  const {frame, points_xyz} = studio.frameData;
  const strip = document.getElementById("camera-strip");
  const grid = document.getElementById("rgb-grid");
  const status = document.getElementById("rgb-status");
  const choice = document.getElementById("camera-choice");
  if (!choice.options.length) {
    choice.add(new Option("6 cameras", ""));
    choice.add(new Option("Follow object", "auto"));
    channels.forEach((ch, i) => choice.add(new Option(labels[i], "CAM_" + ch)));
    choice.add(new Option("Box dimensions", "measurements"));
  }
  const hasImages = frame.camera_channels.length > 0;
  if (!hasImages) studio.largeCamera = null;
  choice.hidden = !!studio.largeCamera;
  document.getElementById("zoom-out").hidden = !studio.largeCamera;
  strip.classList.toggle("zoom", Boolean(studio.largeCamera));
  if (choice.value === "measurements") {
    strip.classList.remove("single-camera");
    if (grid.childElementCount) grid.replaceChildren();
    boxReadout.publish({
      selected: box ? {
        name: trackName(box),
        center: box.center_lidar_xyz,
        size: box.size_wlh,
        yaw: box.yaw_lidar_deg,
        editable: studio._isEditable(),
      } : null,
    });
    return;
  }
  boxReadout.publish(null);
  let chosen = choice.value;
  if (chosen === "auto") {
    chosen = frame.camera_channels.includes("CAM_FRONT") ? "CAM_FRONT" : frame.camera_channels[0] || "";
    let best = -1;
    if (box) for (const channel of frame.camera_channels) {
      const camera = cameraModel(frame,channel);
      if (!camera) continue;
      const p = camera.toCamera(box.center_lidar_xyz);
      if (p.z < 1) continue;
      const [x,y] = camera.pixel(p);
      const {width,height} = frame.camera_models[channel];
      const margin = Math.min(x/width,1-x/width,y/height,1-y/height);
      if (margin >= 0 && margin > best) { chosen=channel; best=margin; }
    }
  }
  const single = studio.largeCamera || chosen;
  strip.classList.toggle("single-camera",Boolean(single));
  const key = `${studio.sceneToken}/${frame.frame_index}/${single || ""}`;
  status.textContent = !hasImages ? "No RGB images for this frame."
    : single && !frame.camera_channels.includes(single) ? "No image from this camera at the current frame."
    : single ? "Scroll to zoom · Drag to pan" : "Select a camera to enlarge";

  if (grid.dataset.frameKey !== key || !grid.childElementCount) {
    grid.dataset.frameKey = key;
    grid.replaceChildren();
    for (const [index, channel] of channels.entries()) {
      const ch = "CAM_"+channel;
      if (single && ch !== single) continue;
      const tile = document.createElement("div");
      const caption = document.createElement("span");
      const canvas = document.createElement("canvas");
      canvas.setAttribute("aria-label", labels[index]);
      tile.dataset.camera = ch;
      tile.append(canvas, caption);
      grid.append(tile);
      caption.textContent = labels[index];
      const unavailable = reason => {
        tile.dataset.unavailable = reason;
        tile.title = labels[index] + " · " + reason;
        tile.removeAttribute("role");
        tile.removeAttribute("tabindex");
        tile.removeAttribute("aria-label");
        tile.onclick = tile.onkeydown = null;
        caption.textContent = labels[index];
        canvas.hidden = true;
      };
      if (!frame.camera_channels.includes(ch)) {
        unavailable("Image missing");
        continue;
      }
      tile.cameraModel = cameraModel(frame, ch);
      const timestamp = frame.camera_models?.[ch]?.timestamp_us;
      if (!tile.cameraModel) caption.textContent += " · Calibration missing";
      if (timestamp) caption.textContent += " · Δ " + Math.round((timestamp-frame.timestamp_us)/1000)+" ms";
      tile.title = caption.textContent;
      if (!single) caption.textContent = labels[index];
      const image = new Image();
      tile.cameraImage = image;
      image.onerror = () => unavailable("Image unavailable");
      image.onload = () => {
        if (!tile.isConnected || !studio.frameData) return;
        tile.style.setProperty("--image-ratio", String(image.naturalWidth / image.naturalHeight));
        canvas.width = image.width;
        canvas.height = image.height;
        renderCamera(studio, studio._selectedFrameBox());
      };
      if (single) {
        enablePan(canvas);
        canvas.onclick = event => {
          if (canvas.moved) return;
          const rect = canvas.getBoundingClientRect();
          const x = (event.clientX-rect.left)*canvas.width/rect.width;
          const y = (event.clientY-rect.top)*canvas.height/rect.height;
          const hit = canvas.hits?.find(b => x>=b.left && x<=b.right && y>=b.top && y<=b.bottom);
          if (hit && studio._selectTrack(hit.id) && event.detail === 2) studio._focusSelected();
        };
      } else {
        tile.tabIndex = 0;
        tile.setAttribute("role", "button");
        tile.setAttribute("aria-label", `Enlarge camera ${labels[index].toLowerCase()}`);
        tile.onclick = () => {
          studio.largeCamera = ch;
          renderCamera(studio,studio._selectedFrameBox());
        };
        tile.onkeydown = event => {
          if ([" ", "Enter"].includes(event.key)) {
            event.preventDefault();
            event.stopPropagation();
            tile.click();
          }
        };
      }
      image.src = "/api/scenes/"+encodeURIComponent(studio.sceneToken)+"/frames/"+frame.frame_index+"/camera/"+ch;
    }
  }
  const showPoints = document.getElementById("rgb-points").checked;
  const showBoxes = document.getElementById("rgb-boxes").checked;
  for (const tile of grid.children) {
    const image = tile.cameraImage;
    if (!image?.naturalWidth || !image.complete) continue;
    const canvas = tile.querySelector("canvas");
    const ctx = canvas.getContext("2d");
    ctx.drawImage(image,0,0);
    canvas.hits = [];
    const model = tile.cameraModel;
    if (!model) continue;
    if (showPoints) overlay(ctx,model,points_xyz,null,false,box);
    if (showBoxes) {
      for (const other of studio._filteredFrameBoxes()) {
        if (other.track_id !== box?.track_id) overlay(ctx,model,[],other,false);
      }
      if (box) overlay(ctx,model,[],box,true);
      for (const reference of studio.research?.overlayBoxes() || []) overlay(ctx,model,[],reference,false);
    }
  }
}

// Axis pairs in the selected object's local coordinate system.
const views = [["pane-top","Top",0,1],["pane-front","Front",1,2],["pane-side","Side",0,2]];
export function renderSections(studio, box) {
  studio.cancelSectionGesture?.();
  const frame = studio.frameData;
  const key = frame ? `${studio.sceneToken}:${frame.frame.frame_index}:${box?.track_id || "scene"}` : null;
  if (studio.sectionView?.key !== key) {
    studio.sectionView = key ? {
      key, center: [...(box?.center_lidar_xyz || studio.sectionCenter || [0,0,-1])],
      yaw: box?.yaw_lidar_deg || 0,
      size: box ? [box.size_wlh[1],box.size_wlh[0],box.size_wlh[2]] : [28,28,8],
      data: frame.points_xyz,
    } : null;
  }
  const view = studio.sectionView;
  // Orthographic handles follow the current box axes after each yaw edit.
  if (box && view && view.yaw !== box.yaw_lidar_deg) {
    view.yaw = box.yaw_lidar_deg;
    view.points = null;
  }
  const [w,l,h] = box?.size_wlh || [0,0,0];
  const size = [l,w,h];
  const theta = (view?.yaw || 0) * Math.PI/180;
  const local = view ? pose(view.center, [Math.cos(theta/2),0,0,Math.sin(theta/2)]).invert() : null;
  const offset = box ? new Vector3(...box.center_lidar_xyz).applyMatrix4(local).toArray() : [0,0,0];
  const yaw0 = box ? box.yaw_lidar_deg*Math.PI/180-theta : 0;
  const inverse = box && pose(box.center_lidar_xyz,box.rotation_lidar_wxyz).invert();
  const tmpSupport = new Vector3();
  studio.supportCount = box ? frame.points_xyz.reduce((count,p) => {
    tmpSupport.fromArray(p).applyMatrix4(inverse);
    return count + Number(Math.abs(tmpSupport.x)<=l/2 && Math.abs(tmpSupport.y)<=w/2 && Math.abs(tmpSupport.z)<=h/2);
  },0) : null;
  document.getElementById("support").textContent = box ? `${studio.supportCount} points` : "";
  if (view && !view.points) {
    const v = new Vector3();
    view.points = view.data.map(p=>v.fromArray(p).applyMatrix4(local).toArray())
      .filter(p=>p.every((n,i)=>Math.abs(n)<=view.size[i]/2+12));
  }
  const canvases = views.map(([id]) => document.getElementById(id).querySelector("canvas"));
  for (const [index,[id,,u,v]] of views.entries()) {
    const c = canvases[index];
    const pane = c.parentElement;
    c.hidden = !view;
    pane.querySelector("p").hidden = Boolean(view);
    const header = pane.closest(".workspace-pane")?.querySelector(".pane-header");
    const control = header?.querySelector(".orbit-btn");
    const yawLabel = header?.querySelector(".section-yaw");
    if (!box && yawLabel) yawLabel.textContent = "";
    if (control) control.disabled = !box;
    c.paintPreview = null;
    if (!view) {
      c.redraw = c.onpointermove = c.onpointerleave = c.onpointerdown = null;
      continue;
    }
    const front = id === "pane-front";
    const horizontal = front && !studio.rearSection ? -1 : 1;
    if (front) c.setAttribute("aria-label", studio.rearSection ? "Rear" : "Front");
    const ctx = c.getContext("2d");
    if (!c.observer) {
      c.observer = new ResizeObserver(() => c.redraw?.());
      c.observer.observe(c.parentElement);
      c.zoomBy = (factor, x = 0, y = 0) => {
        if (studio.cancelSectionGesture || !c.redraw) return;
        const {level, pan} = zoomSection(c.zoomLevel, c.pan, factor, x, y);
        c.zoomLevel = level;
        c.pan = pan;
        c.redraw();
      };
      c.onwheel = e => {
        e.preventDefault();
        const pixels = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? c.clientHeight : 1);
        c.zoomBy(Math.exp(-pixels/500), e.offsetX - c.clientWidth / 2, e.offsetY - c.clientHeight / 2);
      };
      c.oncontextmenu = event => event.preventDefault();
      c.rotation = new Quaternion();
      c.setOrbit = active => {
        studio.cancelSectionGesture?.();
        c.style.cursor = "";
        c.orbit = active;
        c.rotation.identity();
        c.classList.toggle("orbit",active);
        const button = c.closest(".workspace-pane")?.querySelector(".orbit-btn");
        button?.setAttribute("aria-pressed",String(active));
        c.redraw?.();
      };
      c.addEventListener("orbit-toggle", () => c.setOrbit(!c.orbit));
      const resetView = () => {
        c.zoomLevel = 1;
        c.pan = [0,0];
        c.setOrbit(false);
        studio.sectionView = null;
        renderSections(studio,studio._selectedFrameBox());
      };
      c.addEventListener("reset-view", resetView);
      c.ondblclick = e => { if (e.button === 0) resetView(); };
      c.setAttribute("aria-description", "Drag inside the box to move it. Drag an edge or corner to resize. Hold Alt for fine adjustment. Double-click to reset.");
    }
    if (c.viewKey !== key || c.horizontal !== horizontal) {
      c.redraw = null;
      c.zoomLevel = 1;
      c.pan = [0,0];
      c.setOrbit(false);
    }
    c.horizontal = horizontal;
    c.viewKey = key;
    c.redraw = () => {
      const width = c.clientWidth, height = c.clientHeight;
      if (!width || !height) return;
      const dpr = Math.min(2,devicePixelRatio);
      if(c.width !== Math.round(width*dpr)) c.width = Math.round(width*dpr);
      if(c.height !== Math.round(height*dpr)) c.height = Math.round(height*dpr);
      ctx.setTransform(dpr,0,0,dpr,width*dpr/2,height*dpr/2);
      const span = c.orbit ? Math.hypot(...view.size) : null;
      const scale = (box
        ? sectionScale(width, height, span || view.size[u], span || view.size[v])
        : Math.min(width/(view.size[u]+12),height/(view.size[v]+12))) * c.zoomLevel;
      const depth = 3-u-v;
      const slice = Number(document.getElementById("section-depth")?.value || 1);
      const points = view.points.filter(p=>c.orbit || Math.abs(p[depth])<=view.size[depth]/2+slice);
      let handle;
      let center;
      // Rotate the view basis only. Never write orbit angles into the annotation.
      function paint(delta, dims, yaw=yaw0, focus=null) {
        ctx.clearRect(-width/2,-height/2,width,height);
        const camera = c.rotation;
        const tmp = new Vector3();
        const tmpPan = new Vector3(c.pan[0],-c.pan[1],0);
        const project = point => tmp.set(horizontal*point[u],point[v],(u===0 && v===2 ? -1 : 1)*horizontal*point[depth])
          .applyQuaternion(camera).multiplyScalar(scale).add(tmpPan);
        const cos=Math.cos(yaw), sin=Math.sin(yaw);
        for (const p of points) {
          const dx=p[0]-delta[0], dy=p[1]-delta[1];
          ctx.fillStyle = Math.abs(cos*dx+sin*dy)<=dims[0]/2 && Math.abs(cos*dy-sin*dx)<=dims[1]/2 &&
            Math.abs(p[2]-delta[2])<=dims[2]/2 ? "#ffca63" : "#839bb3";
          const pt=project(p);
          ctx.fillRect(pt.x-1.25,-pt.y-1.25,2.5,2.5);
        }
        handle = null;
        if (!box) return;
        const corners = Array.from({length:8},(_,i)=>{
          const a=(i&1?1:-1)*dims[0]/2, b=(i&2?1:-1)*dims[1]/2;
          return project([delta[0]+a*cos-b*sin,delta[1]+a*sin+b*cos,delta[2]+(i&4?1:-1)*dims[2]/2]).clone();
        });
        ctx.lineWidth=1.5;
        ctx.setLineDash(box.source === "preview" ? [7, 5] : []);
        for (let i=0;i<8;i++) for (const bit of [1,2,4]) {
          if (i&bit) continue;
          const a=corners[i],b=corners[i|bit];
          ctx.strokeStyle=getClassColor(box.nuscenes_category || box.class_name);
          ctx.beginPath();ctx.moveTo(a.x,-a.y);ctx.lineTo(b.x,-b.y);ctx.stroke();
        }
        ctx.setLineDash([]);
        center = project(delta).clone();
        if (!c.orbit && studio._isEditable()) {
          handle = drawHandles(ctx, { corners, center, depth, u, v, horizontal, dims, scale, focus });
        }
        const angle = wrap(yaw+theta);
        const degrees = angle.toFixed(1) + "°";
        if (yawLabel && yawLabel.textContent !== degrees) yawLabel.textContent = degrees;
        drawSectionLabel(ctx, {
          width, height, u, v, dims, offset, delta, angle, horizontal, focus, corners, handle,
          orbit: c.orbit, editable: studio._isEditable(),
        });
        if (document.getElementById("section-axes")?.checked) {
          for (const [i,axis] of [[0,[cos,sin,0]],[1,[-sin,cos,0]],[2,[0,0,1]]]) {
            const end=project(delta.map((v,j)=>v+axis[j]*dims[i]*.4)).clone();
            ctx.strokeStyle=["#ff6669","#63ed99","#719dff"][i];
            ctx.beginPath();ctx.moveTo(center.x,-center.y);ctx.lineTo(end.x,-end.y);ctx.stroke();
          }
        }
      }
      const wrap = a=>((a*180/Math.PI%360+540)%360)-180;
      if (!studio.cancelSectionGesture) c.style.cursor = "grab";
      paint(offset,size);
      c.paintPreview = paint;
      bindSectionInput(c, studio,
        { box, size, offset, u, v, horizontal, scale, toWorld: local.clone().invert() },
        {
          width, height, center, handle, paint,
          preview(next, dims, yaw, target) {
            for (const canvas of canvases) canvas.paintPreview?.(next, dims, yaw, canvas === c ? target : null);
          },
          restore() {
            studio._restoreLiveSection(box);
            for (const canvas of canvases) canvas.redraw?.();
          },
        });
    };
    c.redraw();
  }
}
