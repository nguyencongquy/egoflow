import { trackName } from "./state.js";
import { Vector3, Quaternion } from "../vendor/three/three.module.js";
import { cameraModel, pose } from "./camera-projection.js";

function overlay(ctx, model, points, box, selected) {
  for (const xyz of points) {
    const p = model.toCamera(xyz);
    if (p.z < 1) continue;
    const [x,y] = model.pixel(p);
    ctx.fillStyle = p.z < 12 ? "#ffcd47bb" : "#35ecffad";
    ctx.fillRect(x,y,3,3);
  }
  if (!box) return;
  const [w,l,h] = box.size_wlh;
  const matrix = pose(box.center_lidar_xyz, box.rotation_lidar_wxyz);
  const corners = Array.from({length:8}, (_,i) => {
    const p = new Vector3(i&1 ? l/2 : -l/2, i&2 ? w/2 : -w/2, i&4 ? h/2 : -h/2);
    return model.toCamera(p.applyMatrix4(matrix).toArray());
  });
  ctx.strokeStyle = selected ? "#52ff99" : "#74dfff";
  ctx.lineWidth = selected ? 6 : 3;
  ctx.setLineDash(box.source === "preview" ? [12,8] : []);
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
      ctx.fillStyle = "#52ff99";
      ctx.font = "bold 25px sans-serif";
      ctx.fillText(trackName(box),Math.min(...xs),Math.max(28,Math.min(...ys)-6));
    }
  }
}

const channels = ["FRONT_LEFT","FRONT","FRONT_RIGHT","BACK_LEFT","BACK","BACK_RIGHT"];
const labels = ["Trước trái","Trước","Trước phải","Sau trái","Sau","Sau phải"];

function enablePan(canvas) {
  let zoom = 1, x = 0, y = 0;
  const apply = () => {
    const dx = (zoom-1)*canvas.clientWidth/2;
    const dy = (zoom-1)*canvas.clientHeight/2;
    x = Math.max(-dx,Math.min(dx,x));
    y = Math.max(-dy,Math.min(dy,y));
    canvas.style.transform = 'translate('+x+'px,'+y+'px) scale('+zoom+')';
  };
  canvas.zoomBy = factor => {
    zoom = Math.min(6,Math.max(1,zoom*factor));
    apply();
  };
  canvas.onwheel = event => {
    event.preventDefault();
    canvas.zoomBy(Math.exp(-event.deltaY/500));
  };
  canvas.onpointerdown = e => {
    canvas.moved = false;
    canvas.setPointerCapture(e.pointerId);
    canvas.onpointermove = move => {
      if (Math.hypot(move.clientX-e.clientX,move.clientY-e.clientY)>3) canvas.moved = true;
      x += move.movementX;
      y += move.movementY;
      apply();
    };
    canvas.onlostpointercapture = () => { canvas.onpointermove = null; };
  };
}

export function renderCamera(studio, box) {
  const {frame, points_xyz} = studio.frameData;
  const strip = document.getElementById("camera-strip");
  const grid = document.getElementById("rgb-grid");
  const status = document.getElementById("rgb-status");
  const choice = document.getElementById("camera-choice");
  const layout = document.getElementById("pane-layout");
  if (!choice.options.length) {
    choice.add(new Option("Theo vật thể","auto"));
    choice.add(new Option("6 camera", ""));
    channels.forEach((ch,i) => choice.add(new Option(labels[i],"CAM_"+ch)));
    choice.value = layout.value === "classic" ? "" : "auto";
    choice.onchange = () => {
      studio.largeCamera = null;
      renderCamera(studio,studio._selectedFrameBox());
    };
    layout.addEventListener("change", () => {
      choice.value = layout.value === "classic" ? "" : "auto";
      choice.onchange();
    });
  }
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
  choice.hidden = !!studio.largeCamera;
  const key = `${studio.sceneToken}/${frame.frame_index}/${single || ""}`;
  strip.classList.toggle("zoom", Boolean(studio.largeCamera));
  document.getElementById("zoom-out").hidden = !studio.largeCamera;
  status.textContent = !frame.camera_channels.length ? "Cảnh này thiếu ảnh camera." :
    single ? "Cuộn để thu phóng · Kéo ảnh để di chuyển" : "Chọn ảnh để phóng to";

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
      if (!frame.camera_channels.includes(ch)) {
        caption.textContent += " · Thiếu ảnh";
        continue;
      }
      tile.cameraModel = cameraModel(frame, ch);
      const timestamp = frame.camera_models?.[ch]?.timestamp_us;
      if (!tile.cameraModel) caption.textContent += " · Thiếu hiệu chuẩn";
      if (timestamp) caption.textContent += " · Δ " + Math.round((timestamp-frame.timestamp_us)/1000)+" ms";
      const image = new Image();
      tile.cameraImage = image;
      image.onerror = () => { caption.textContent += " · Lỗi tải ảnh"; };
      image.onload = () => {
        if (!tile.isConnected || !studio.frameData) return;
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
        tile.setAttribute("aria-label", `Phóng to camera ${labels[index].toLowerCase()}`);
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
    if (showPoints) overlay(ctx,model,points_xyz,null);
    if (showBoxes) {
      for (const other of studio._filteredFrameBoxes()) {
        if (other.track_id !== box?.track_id) overlay(ctx,model,[],other,false);
      }
      if (box) overlay(ctx,model,[],box,true);
    }
  }
}

// Axis pairs in the selected object's local coordinate system.
const views = [["pane-top","Trên",0,1],["pane-front","Trước",1,2],["pane-side","Bên",0,2]];
export function renderSections(studio, box) {
  for (const [id] of views) {
    const pane = document.getElementById(id);
    const canvas = pane.querySelector("canvas");
    const control = pane.closest(".workspace-pane")?.querySelector(".orbit-btn");
    if (control) control.disabled = !box;
    if (!box && canvas.orbit) {
      canvas.redraw=null;
      canvas.setOrbit(false);
    }
    canvas.hidden = !box;
    if (!box) {
      canvas.redraw = null;
      canvas.onpointerdown = null;
    }
    pane.querySelector("p").hidden = Boolean(box);
  }
  if (!box) {
    studio.supportCount = null;
    document.getElementById("support").textContent = "";
    return;
  }
  const local = pose(box.center_lidar_xyz,box.rotation_lidar_wxyz).invert();
  const [w,l,h] = box.size_wlh;
  const size = [l,w,h];
  const points = [];
  for (const xyz of studio.frameData.points_xyz) {
    const p = new Vector3(...xyz).applyMatrix4(local).toArray();
    if (p.every((v,i)=>Math.abs(v)<size[i]/2+0.8)) points.push(p);
  }
  const inside = points.filter(p=>p.every((v,i)=>Math.abs(v)<=size[i]/2));
  studio.supportCount = inside.length;
  document.getElementById("support").textContent = inside.length
    ? inside.length+" điểm trong hộp" : "0 điểm · Cần kiểm tra";
  for (const [id,,u,v] of views) {
    const c = document.getElementById(id).querySelector("canvas");
    const front = id === "pane-front";
    const horizontal = front && !studio.rearSection ? -1 : 1;
    const ctx = c.getContext("2d");
    if (!c.observer) {
      c.observer = new ResizeObserver(() => c.redraw?.());
      c.observer.observe(c.parentElement);
      c.zoomBy = factor => {
        c.zoomLevel = Math.max(0.35,Math.min(6,(c.zoomLevel || 1)*factor));
        c.redraw?.();
      };
      c.onwheel = e => {
        e.preventDefault();
        c.zoomBy(Math.exp(-e.deltaY/500));
      };
      c.oncontextmenu = event => event.preventDefault();
      c.rotation = new Quaternion();
      c.setOrbit = active => {
        c.orbit = active;
        c.rotation.identity();
        c.classList.toggle("orbit",active);
        const button = c.closest(".workspace-pane")?.querySelector(".orbit-btn");
        button?.setAttribute("aria-pressed",String(active));
        c.redraw?.();
      };
      c.addEventListener("orbit-toggle", () => c.setOrbit(!c.orbit));
      c.ondblclick = () => { c.zoomLevel = 1; c.setOrbit(false); };
      c.title = "360° hoặc kéo chuột phải để xem quanh hộp · Shift + kéo ngang để đổi hướng hộp · Nhấp đúp để đặt lại";

    }
    if (c.track !== box.track_id || c.horizontal !== horizontal) {
      c.redraw = null;
      c.zoomLevel = 1;
      c.setOrbit(false);
    }
    c.horizontal = horizontal;
    c.track = box.track_id;
    c.redraw = () => {
      const width = c.clientWidth, height = c.clientHeight;
      if (!width || !height) return;
      const dpr = Math.min(2,devicePixelRatio);
      c.width = Math.round(width*dpr);
      c.height = Math.round(height*dpr);
      ctx.setTransform(dpr,0,0,dpr,width*dpr/2,height*dpr/2);
      const span = c.orbit ? Math.hypot(...size) : null;
      const scale = Math.min(width/((span || size[u])+0.7),height/((span || size[v])+0.6))*c.zoomLevel;
      // Rotate the view basis only. Never write orbit angles into the annotation.
      function paint(delta, dims, yaw=0) {
        ctx.clearRect(-width/2,-height/2,width,height);
        const depth = 3-u-v;
        const camera = c.rotation;
        const tmp = new Vector3();
        const project = point => tmp.set(horizontal*point[u],point[v],(u===0 && v===2 ? -1 : 1)*horizontal*point[depth])
          .applyQuaternion(camera).multiplyScalar(scale);
        const cos=Math.cos(yaw), sin=Math.sin(yaw);
        for (const p of points) {
          const dx=p[0]-delta[0], dy=p[1]-delta[1];
          ctx.fillStyle = Math.abs(cos*dx+sin*dy)<=dims[0]/2 && Math.abs(cos*dy-sin*dx)<=dims[1]/2 &&
            Math.abs(p[2]-delta[2])<=dims[2]/2 ? "#ffca63" : "#839bb3";
          const pt=project(p);
          ctx.fillRect(pt.x-1.25,-pt.y-1.25,2.5,2.5);
        }
        const corners = Array.from({length:8},(_,i)=>{
          const a=(i&1?1:-1)*dims[0]/2, b=(i&2?1:-1)*dims[1]/2;
          return project([delta[0]+a*cos-b*sin,delta[1]+a*sin+b*cos,delta[2]+(i&4?1:-1)*dims[2]/2]).clone();
        });
        ctx.lineWidth=1.5;
        for (let i=0;i<8;i++) for (const bit of [1,2,4]) {
          if (i&bit) continue;
          const a=corners[i],b=corners[i|bit];
          ctx.strokeStyle=c.orbit && (i&1) ? "#79efb8" : "#55e3ef";
          ctx.beginPath();ctx.moveTo(a.x,-a.y);ctx.lineTo(b.x,-b.y);ctx.stroke();
        }
        if (!c.orbit && !yaw) {
          ctx.fillStyle="#defaff";
          for (const a of corners) ctx.fillRect(a.x-4,-a.y-4,8,8);
        }
        if (!c.orbit && !yaw && width>225 && height>105 && height-dims[v]*scale>38) {
          ctx.fillStyle="#a9c4d6";
          ctx.font="11px system-ui";
          ctx.fillText("Shift + kéo ngang để xoay hộp",8-width/2,height/2-7);
        }
        if (c.orbit || yaw) {
          ctx.fillStyle="#b3f6e7";
          ctx.font="12px system-ui";
          ctx.fillText(yaw ? "Hướng hộp "+(box.yaw_lidar_deg+yaw*180/Math.PI).toFixed(1)+"°" :
            "Kéo để xoay · Nhấp đúp để chỉnh", 8-width/2,16-height/2);
        }
      }
      paint([0,0,0],size);
      c.onpointerdown = e => {
        if (!e.isPrimary || ![0,2].includes(e.button)) return;
        const turnBox=e.shiftKey && e.button===0;
        if (!turnBox && (c.orbit || e.button===2)) {
          if (!c.orbit) c.setOrbit(true);
          studio.stopPlay();
          c.setPointerCapture(e.pointerId);
          const initial=c.rotation.clone();
          c.onpointermove=move=>{
            const dx=move.clientX-e.clientX, dy=move.clientY-e.clientY;
            const qx=new Quaternion().setFromAxisAngle(new Vector3(1,0,0),dy*Math.PI/Math.max(height,100));
            const qy=new Quaternion().setFromAxisAngle(new Vector3(0,1,0),dx*2*Math.PI/width);
            c.rotation.copy(qy).multiply(qx).multiply(initial).normalize();
            c.redraw?.();
          };
          c.onlostpointercapture=()=>{c.onpointermove=c.onlostpointercapture=null;};
          return;
        }
        if (!studio._isEditable()) return;
        if (turnBox) {
          studio.stopPlay();
          c.setPointerCapture(e.pointerId);
          const angle=move=>(move.clientX-e.clientX)*2*Math.PI/width;
          c.onpointermove=move=>paint([0,0,0],size,angle(move));
          c.onlostpointercapture=()=>{
            c.onpointermove=c.onpointerup=c.onlostpointercapture=null;
            c.redraw?.();
          };
          c.onpointerup=end=>{
            if (studio._selectedFrameBox()!==box || Math.abs(end.clientX-e.clientX)<2) return;
            const deg=box.yaw_lidar_deg+angle(end)*180/Math.PI;
            studio._editDraftGeometry({...box,yaw_lidar_deg:((deg%360+540)%360)-180});
          };
          return;
        }
        studio.stopPlay();
        const x = (e.offsetX-width/2)*horizontal, y = height/2-e.offsetY;
        const edgeX = Math.abs(x)-size[u]*scale/2, edgeY = Math.abs(y)-size[v]*scale/2;
        if (edgeX>9 || edgeY>9) return;
        const resize = Math.abs(edgeX)<9 && Math.abs(edgeY)<9;
        const frame = studio.frameIndex;
        c.setPointerCapture(e.pointerId);
        let pending;
        const update = event => {
          const delta = [0,0,0], dims = [...size];
          delta[u] = horizontal*(event.clientX-e.clientX)/scale;
          delta[v] = (e.clientY-event.clientY)/scale;
          if (resize) {
            for (const [axis,sign] of [[u,Math.sign(x)],[v,Math.sign(y)]]) {
              dims[axis] = Math.max(0.1,Math.min(40,size[axis]+sign*delta[axis]));
              delta[axis] = sign*(dims[axis]-size[axis])/2;
            }
          }
          paint(delta,dims);
          return {...box, size_wlh:[dims[1],dims[0],dims[2]],
            center_lidar_xyz:new Vector3(...delta).applyMatrix4(local.clone().invert()).toArray()};
        };
        c.onpointermove = move => {
          cancelAnimationFrame(pending);
          pending = requestAnimationFrame(()=>update(move));
        };
        const stop = () => {
          cancelAnimationFrame(pending);
          c.onpointermove = c.onpointerup = c.onlostpointercapture = null;
          c.redraw?.();
        };
        c.onlostpointercapture = stop;
        c.onpointerup = end => {
          const moved = Math.hypot(end.clientX-e.clientX,end.clientY-e.clientY)>1;
          const edited = update(end);
          stop();
          if (moved && frame === studio.frameIndex && studio._selectedFrameBox() === box) studio._editDraftGeometry(edited);
        };
      };
    };
    c.redraw();
  }
}
