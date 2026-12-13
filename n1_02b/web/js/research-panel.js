import { el } from "./state.js";
import { renderCamera } from "./projections.js";

const METHODS = {
  linear: "Linear", auto: "Hermite tự động", dynamic: "Dynamic Multi-Anchor",
  c07_ma: "C07 Kinematic", c09_2a: "C09 GBDT 2 mốc", c09_ma: "C09 GBDT nhiều mốc",
  hold: "Giữ vị trí global", cv: "Vận tốc không đổi", imm_adaptive: "IMM thích nghi (thử nghiệm)",
  wp4_2hz: "WP4 LiDAR 2 Hz (thử nghiệm)", wp4_20hz: "WP4 LiDAR 20 Hz (thử nghiệm)",
};

const HELP = {
  static: "So sánh tâm global và tâm LiDAR khi xe tải gần đứng yên nhưng ego di chuyển.",
  long_gap: "Xem 22 khung giữa hai mốc cách 11,5 s. Nhiều khung thiếu điểm, cần đối chiếu RGB.",
  turn: "So sánh Linear, Hermite, Dynamic, C07 và C09 với 2 mốc. Bật mốc ngoài đoạn để thử ngân sách 4 mốc.",
  speed_change: "Xem các vị trí lệch khi vận tốc thay đổi dù có đủ hai mốc.",
  occlusion: "Theo cùng instance qua đoạn ít điểm. Thiếu điểm không đồng nghĩa vật thể biến mất.",
  vru: "Đổi hướng và hộp nhỏ làm IoU nhạy với sai số. Dùng kết quả để chọn khung kiểm tra.",
  forward: "Khóa lịch sử tại mốc cuối. Dữ liệu nhãn F+1–F+10 chỉ dùng để chấm điểm.",
  correction: "So sánh mốc tham chiếu, sửa hộp trong workspace, đặt mốc K rồi chạy lại bằng mốc đang lưu.",
};

const byId = id => document.getElementById(id);
const route = (token, mode) => `#/scenes/${encodeURIComponent(token)}?mode=${mode}`;
const display = value => value == null ? "—" : Number(value).toLocaleString("vi-VN", {maximumFractionDigits: 3});
const availableColors = {gt:"#73db9d", baseline:"#b0bbc6", prediction:"#55dced", anchor:"#ffd167"};

async function researchGet(path, signal) {
  const response = await fetch("/api/research"+path, {signal});
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || response.status);
  return data;
}

export class ResearchPanel {
  constructor(studio) {
    this.studio = studio;
    this.data = researchGet("").catch(() => null);
    this.data.then(data => { if (data) this.bindQueue(data); });
    byId("research-run").addEventListener("click", () => this.compare());
    byId("research-oracle").addEventListener("click", () => this.oracle());
    byId("research-worst").addEventListener("click", () => this.jump(this.result?.worst_frame, true));
    for (const cb of document.querySelectorAll(".research-layers input")) {
      cb.addEventListener("input", () => this.renderFrame());
    }
    byId("research-input").addEventListener("change", () => {
      byId("research-outer").disabled = byId("research-input").value !== "seeded" || !this.case?.outer_anchors.length;
    });
  }

  bindQueue(data) {
    const section = byId("research-entry");
    const note = byId("research-entry-note");
    const buttons = [...section.querySelectorAll("button[data-research-mode]")];
    const render = mode => {
      for(const b of buttons) b.setAttribute("aria-pressed",String(b.dataset.researchMode===mode));
      byId("research-entry-title").textContent = "Thực hành với dữ liệu nuScenes";
      note.textContent = {
        clean:"Cảnh thật, SQLite riêng, bắt đầu với 0 hộp.",
        guide:"Tám kịch bản trên LiDAR và RGB thật. Các mốc dựng sẵn lấy từ tham chiếu nuScenes.",
        benchmark:"Tính lại dự đoán và đối chiếu với tham chiếu nuScenes trong cùng workspace.",
      }[mode];
      const list = mode === "clean" ? data.clean : data.cases;
      byId("research-cards").replaceChildren(...list.map(c => {
        const title = c.title || c.scene;
        const frame = c.range ? `${c.scene} · F${c.range[0]}–F${c.range[1]} · ${display(c.profile.range_seconds)} s` : "Bắt đầu từ hộp đầu tiên";
        return el("a", {href:route(c.scene_token,mode), class:"research-card"},
                  el("strong",{},c.id ? `${c.id} · ${title}` : title),el("span",{},frame));
      }));
    };
    for (const b of buttons) b.addEventListener("click", () => render(b.dataset.researchMode));
    section.hidden = false;
    render("guide");
  }

  async enter(sceneToken) {
    this.leave();
    const data = await this.data;
    if (this.studio.sceneToken !== sceneToken) return;
    this.case = data?.cases.find(c => c.scene_token === sceneToken);
    if (!this.case) return;
    const mode = new URLSearchParams(location.hash.split("?")[1]).get("mode");
    this.benchmark = mode === "benchmark";
    const c = this.case;
    byId("research-panel").hidden = false;
    byId("research-panel").open = true;
    byId("research-controls").hidden = !this.benchmark;
    byId("research-summary").replaceChildren(
      el("p", {class:"research-case-title"},c.title),
      el("p", {},HELP[c.kind]),
      el("p", {},`${c.scene} · ${c.category} · F${c.range[0]}–F${c.range[1]} · ${display(c.profile.range_seconds)} s`),
      el("p", {class:"research-note"},`Mốc tham chiếu · F${c.anchors.join(", F")} · ${c.track_id}`),
      el("div",{id:"research-runtime-meta"})
    );
    byId("research-mode-link").textContent = this.benchmark ? "Về demo chỉnh nhãn" : "So sánh thuật toán";
    byId("research-mode-link").href = route(c.scene_token,this.benchmark ? "guide" : "benchmark");
    byId("research-anchors").replaceChildren(...c.anchors.map(i =>
      el("button",{class:"btn btn-xs",type:"button",onclick:()=>this.jump(i)},`Mốc F${i}`)));
    byId("research-method").replaceChildren(...c.methods.map(id=>el("option",{value:id},METHODS[id]||id)));
    byId("research-method").value = c.cutoff == null ? "auto" : "cv";
    byId("research-input").value = "seeded";
    byId("research-outer").checked = false;
    byId("research-outer").disabled = !c.outer_anchors.length;
    byId("research-result").textContent = "";
    byId("research-oracle-result").textContent = "";
    byId("research-oracle").hidden = c.cutoff != null;
    byId("research-run").disabled = false;
    byId("research-worst").hidden = true;
    document.querySelector('[data-lidar-mode="annotation"]').click();
    await this.jump(c.range[0]);
  }

  leave() {
    this.request?.abort();
    this.case = this.result = null;
    this.benchmark = false;
    byId("research-panel").hidden = true;
    byId("research-chart").hidden = true;
    this.studio.viewer3d?.setResearch([]);
  }

  async compare() {
    if (!this.case || !this.benchmark) return;
    this.request?.abort();
    const request = new AbortController();
    this.request = request;
    this.result = null;
    this.renderFrame();
    byId("research-worst").hidden = true;
    byId("research-chart").hidden = true;
    byId("research-run").disabled = true;
    const out = byId("research-result");
    out.textContent = "Đang tính trên backend…";
    const input = byId("research-input").value;
    const params = new URLSearchParams({method:byId("research-method").value,input,outer:String(byId("research-outer").checked)});
    try {
      const result = await researchGet(`/${this.case.id}?${params}`,request.signal);
      if (request !== this.request) return;
      this.result = result;
      const low = result.rows.find(r => r.frame === result.worst_frame)?.score?.iou_3d;
      const runtime = result.case_diagnostics.map(x=>x.refinement).filter(Boolean).join(", ");
      out.textContent = `${result.scored}/${result.targets} khung chấm · IoU thấp nhất ${display(low)} · ${display(result.latency_ms)} ms${runtime ? " · "+runtime : ""}`;
      byId("research-worst").hidden = result.worst_frame == null;
      this.renderChart();
      this.renderFrame();
    } catch (err) {
      if (!request.signal.aborted) out.textContent = err.message;
    } finally {
      if (request === this.request) byId("research-run").disabled = false;
    }
  }

  async oracle() {
    if (!this.case || !this.benchmark || this.case.cutoff != null) return;
    const id = this.case.id;
    const out = byId("research-oracle-result");
    out.textContent = "Đang hậu kiểm với tham chiếu…";
    try {
      const value = await researchGet(`/${id}/oracle`);
      if (this.case?.id !== id || !this.benchmark) return;
      out.textContent = value.has_passing_pair ?
        `Hậu kiểm · F${value.left_frame}–F${value.right_frame} · ${display(value.elapsed_s)} s · min IoU ${display(value.min_iou_3d)}.` :
        "Hậu kiểm · chưa tìm thấy đoạn liên tục đạt 0,95.";
    } catch(err) {
      if (this.case?.id === id && this.benchmark) out.textContent = err.message;
    }
  }

  async jump(frame, focus = false) {
    if (frame == null || !this.case) return;
    const studio = this.studio;
    if (!studio.allowNavigation()) return;
    if (studio.selectedTrackId !== this.case.track_id) studio._selectTrack(this.case.track_id);
    await studio.loadFrame(frame);
    if (focus && studio.frameIndex === frame) {
      const box = studio._selectedFrameBox() || this.row()?.prediction || this.row()?.gt;
      if (box) studio.viewer3d?.focus(box);
    }
  }

  row() { return this.result?.rows.find(row=>row.frame===this.studio.frameIndex); }

  layers() {
    return new Set([...document.querySelectorAll(".research-layers input:checked")].map(x=>x.value));
  }

  overlayBoxes() {
    if (!this.benchmark) return [];
    const row = this.row();
    const layers = this.layers();
    return Object.entries(availableColors).flatMap(([key,color]) =>
      layers.has(key) && row?.[key] ? [{...row[key], research_color:color}] : []);
  }

  renderFrame() {
    const studio = this.studio;
    if (!studio.frameData || !this.case) return;
    const meta = byId("research-runtime-meta");
    const box = studio._selectedFrameBox();
    const seg = studio._findSegmentForTrackAtFrame(studio.selectedTrackId,studio.frameIndex);
    if (meta) {
      const prov = box?.provenance || box || {};
      const anchors = prov.anchor_frame_indices || seg?.anchor_frames || [];
      const span = seg ? ` · ${display(seg.span_s)} s · ${Math.max(0,seg.end_frame-seg.start_frame-1)} khung giữa mốc` : "";
      meta.replaceChildren(
        el("p",{},`Yêu cầu: ${prov.method_requested || "—"} · Thực tế: ${box?.method_used || "—"}`),
        el("p",{},`Mốc: ${anchors.map(i=>"F"+i).join(", ") || "—"}${span}`),
        el("p",{},`Độ tin cậy: ${display(seg?.est_all_pass_prob_095)} · Khung kiểm tra: ${seg?.suggested_review_frame == null ? "—" : "F"+seg.suggested_review_frame}`),
        ...(prov.fallback_reason ? [el("p",{},`Fallback: ${prov.fallback_reason}`)] : []),
        ...(seg?.suggested_review_frame == null ? [] : [el("button", {
          type:"button", class:"btn btn-xs", onclick:()=>this.jump(seg.suggested_review_frame,true),
        }, `Kiểm tra F${seg.suggested_review_frame}`)]),
      );
    }
    const row = this.row(), layers = this.layers();
    const trajectories = layers.has("trajectory") && this.result ? [
      {color:availableColors.prediction, points:this.result.rows.flatMap(r=>r.prediction?[r.prediction.center_xyz]:[])},
      ...(layers.has("gt") ? [{color:availableColors.gt,points:this.result.rows.flatMap(r=>r.gt?[r.gt.center_xyz]:[])}] : []),
      ...(layers.has("baseline") ? [{color:availableColors.baseline,points:this.result.rows.flatMap(r=>r.baseline?[r.baseline.center_xyz]:[])}] : []),
    ] : [];
    if (layers.has("error") && row?.prediction && row.gt) trajectories.push({color:"#ffab67",points:[row.gt.center_xyz,row.prediction.center_xyz]});
    studio.viewer3d?.setResearch(this.overlayBoxes(),trajectories,studio.frameData.frame.lidar_transforms);
    if (this.benchmark) {
      renderCamera(studio, box);
      const method = row?.prediction?.method_used;
      const fallback = row?.prediction?.fallback_reason;
      byId("research-frame-report").textContent = row ? `F${row.frame} · ${row.status==="anchor" ? "Mốc, không chấm" :
        (row.score ? `IoU ${display(row.score.iou_3d)} · lệch ${display(row.score.xyz_err_m)} m · ${method}` : "Thiếu bằng chứng")}${fallback ? " · "+fallback : ""}${row.beyond_recommended_stop ? " · Vượt ngưỡng dừng IMM" : ""}` : "";
      for(const button of byId("research-chart").children) button.classList.toggle("is-active",+button.dataset.frame===studio.frameIndex);
    }
  }

  renderChart() {
    const chart = byId("research-chart");
    chart.hidden = !this.result;
    chart.replaceChildren(...this.result.rows.map(row=>{
      const iou = row.score?.iou_3d;
      const status = row.status === "anchor" ? "anchor" : !row.score ? "missing" :
        row.frame === this.result.worst_frame ? "worst" : row.beyond_recommended_stop || iou < .95 ? "risk" : "pass";
      const name = `F${row.frame} · ${iou == null ? status : "3D IoU "+display(iou)}${row.visibility===1?" · che khuất":""}`;
      const marker = el("button",{type:"button",title:name,"aria-label":name,dataset:{frame:row.frame,state:status,visibility:row.visibility||0},
        onclick:()=>this.jump(row.frame,row.frame===this.result.worst_frame)},row.frame);
      marker.style.setProperty("--iou",Math.round((iou||0)*100)+"%");
      return marker;
    }));
  }
}
