import { getClassColor, trackName } from "./state.js";
import { Vector3, Quaternion } from "../vendor/three/three.module.js";
import { cameraModel, pose } from "./camera-projection.js";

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
const views = [["pane-top","Trên",0,1],["pane-front","Trước",1,2],["pane-side","Bên",0,2]];
export function renderSections(studio, box) {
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
  document.getElementById("support").textContent = box ? `${studio.supportCount} điểm trong hộp` : "";
  if (view && !view.points) {
    const v = new Vector3();
    view.points = view.data.map(p=>v.fromArray(p).applyMatrix4(local).toArray())
      .filter(p=>p.every((n,i)=>Math.abs(n)<=view.size[i]/2+12));
  }
  for (const [id,,u,v] of views) {
    const c = document.getElementById(id).querySelector("canvas");
    const pane = c.parentElement;
    c.hidden = !view;
    pane.querySelector("p").hidden = Boolean(view);
    const control = pane.closest(".workspace-pane")?.querySelector(".orbit-btn");
    if (control) control.disabled = !box;
    if (!view) {
      c.redraw = null;
      c.onpointerdown = null;
      continue;
    }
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
      c.ondblclick = () => {
        c.zoomLevel = 1; c.pan = [0,0]; c.setOrbit(false);
        studio.sectionView = null;
        renderSections(studio,studio._selectedFrameBox());
      };
      c.title = "";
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
      const scale = Math.min(width/((span || view.size[u])+(box ? 5 : 12)),height/((span || view.size[v])+(box ? 4 : 12)))*c.zoomLevel;
      const depth = 3-u-v;
      const slice = Number(document.getElementById("section-depth")?.value || 1);
      const points = view.points.filter(p=>c.orbit || Math.abs(p[depth])<=view.size[depth]/2+slice);
      let handle;
      let handles = [];
      let center;
      // Rotate the view basis only. Never write orbit angles into the annotation.
      function paint(delta, dims, yaw=yaw0) {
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
        handles = [];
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
        if (!c.orbit) {
          handles = corners.map((p,i)=>({p,i})).filter(({i})=>!(i & (1<<depth)));
          ctx.fillStyle="#defaff";
          for (const {p:a} of handles) {
            ctx.fillRect(a.x-4,-a.y-4,8,8);
            ctx.strokeRect(a.x-4,-a.y-4,8,8);
          }
          if (id === "pane-top") {
            const side = project([delta[0]-sin*dims[1]/2,delta[1]+cos*dims[1]/2,delta[2]]).clone();
            const d = side.clone().sub(center).normalize();
            handle = side.clone().addScaledVector(d,16);
            handle.x=Math.max(10-width/2,Math.min(width/2-10,handle.x));
            handle.y=Math.max(10-height/2,Math.min(height/2-10,handle.y));
            ctx.beginPath();ctx.moveTo(side.x,-side.y);ctx.lineTo(handle.x,-handle.y);ctx.stroke();
            ctx.beginPath();ctx.arc(handle.x,-handle.y,5,0,2*Math.PI);ctx.fill();
          }
          ctx.fillStyle="#defaff";
          ctx.font="11px system-ui";
          ctx.fillText(`Yaw ${wrap(yaw+theta).toFixed(1)}°`,8-width/2,16-height/2);
        }
        if (document.getElementById("section-axes")?.checked) {
          for (const [i,axis] of [[0,[cos,sin,0]],[1,[-sin,cos,0]],[2,[0,0,1]]]) {
            const end=project(delta.map((v,j)=>v+axis[j]*Math.max(0.8,dims[i]/2))).clone();
            ctx.strokeStyle=["#ff6669","#63ed99","#719dff"][i];
            ctx.beginPath();ctx.moveTo(center.x,-center.y);ctx.lineTo(end.x,-end.y);ctx.stroke();
          }
        }
      }
      const wrap = a=>((a*180/Math.PI+540)%360)-180;
      const point = e=>[e.offsetX-width/2,height/2-e.offsetY];
      const hitTurn = ([x,y])=>handle && Math.hypot(x-handle.x,y-handle.y)<=9;
      const cornerAt = ([x,y]) => handles.map(({p,i})=>({p,i,d:Math.hypot(p.x-x,p.y-y)}))
        .sort((a,b)=>a.d-b.d).find(h=>h.d<=Math.min(12,Math.min(size[u],size[v])*scale*.42));
      c.onmousemove = e=>{
        const h=cornerAt(point(e));
        c.style.cursor = hitTurn(point(e)) || e.shiftKey ? "ew-resize" : h ?
          ((h.p.x-center.x)*(h.p.y-center.y)>0 ? "nesw-resize" : "nwse-resize") : "";
      };
      paint(offset,size);
      c.onpointerdown = e => {
        if (!e.isPrimary || ![0,1,2].includes(e.button)) return;
        const cursor=point(e);
        const turnBox=box && e.button===0 && (e.shiftKey || hitTurn(cursor));
        if (e.button === 1 || (!box && e.button === 0)) {
          c.setPointerCapture(e.pointerId);
          const [x,y]=c.pan;
          c.onpointermove=m=>{ c.pan=[x+m.clientX-e.clientX,y+m.clientY-e.clientY]; c.redraw(); };
          c.onlostpointercapture=()=>{ c.onpointermove=null; };
          return;
        }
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
        if (!box || !studio._isEditable()) return;
        if (turnBox) {
          studio.stopPlay();
          c.setPointerCapture(e.pointerId);
          const initialAngle=Math.atan2(cursor[1]-center.y,cursor[0]-center.x);
          const angle=move=>e.shiftKey ? (move.clientX-e.clientX)*2*Math.PI/width :
            Math.atan2(cursor[1]-center.y-(move.clientY-e.clientY),cursor[0]-center.x+(move.clientX-e.clientX))-initialAngle;
          let animation=0;
          c.onpointermove=move=>{
            cancelAnimationFrame(animation);
            animation=requestAnimationFrame(()=>{
              paint(offset,size,yaw0+angle(move));
              studio._showLiveSection({...box,yaw_lidar_deg:wrap(theta+yaw0+angle(move))});
            });
          };
          c.onlostpointercapture=()=>{
            cancelAnimationFrame(animation);
            studio._restoreLiveSection(box);
            c.onpointermove=c.onpointerup=c.onlostpointercapture=null;
            c.redraw?.();
          };
          c.onpointerup=end=>{
            if (studio._selectedFrameBox()!==box || Math.hypot(end.clientX-e.clientX,end.clientY-e.clientY)<2) return;
            const deg=box.yaw_lidar_deg+angle(end)*180/Math.PI;
            studio._editDraftGeometry({...box,yaw_lidar_deg:((deg%360+540)%360)-180});
          };
          return;
        }
        studio.stopPlay();
        const x = (cursor[0]-center.x)*horizontal, y = cursor[1]-center.y;
        const resize = cornerAt(cursor);
        if (!resize && (Math.abs(x)>size[u]*scale/2+9 || Math.abs(y)>size[v]*scale/2+9)) return;
        const frame = studio.frameIndex;
        c.setPointerCapture(e.pointerId);
        let pending;
        const update = event => {
          const delta = [0,0,0], dims = [...size];
          delta[u] = horizontal*(event.clientX-e.clientX)/scale;
          delta[v] = (e.clientY-event.clientY)/scale;
          if (resize) {
            for (const [axis,sign] of [[u,resize.i&(1<<u)?1:-1],[v,resize.i&(1<<v)?1:-1]]) {
              dims[axis] = Math.max(0.1,Math.min(40,size[axis]+sign*delta[axis]));
              delta[axis] = sign*(dims[axis]-size[axis])/2;
            }
          }
          const next=delta.map((x,i)=>x+offset[i]);
          paint(next,dims);
          return {...box, size_wlh:[dims[1],dims[0],dims[2]],
            center_lidar_xyz:new Vector3(...next).applyMatrix4(local.clone().invert()).toArray()};
        };
        c.onpointermove = move => {
          cancelAnimationFrame(pending);
          pending = requestAnimationFrame(()=>studio._showLiveSection(update(move)));
        };
        const stop = () => {
          cancelAnimationFrame(pending);
          c.onpointermove = c.onpointerup = c.onlostpointercapture = null;
          studio._restoreLiveSection(box);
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
