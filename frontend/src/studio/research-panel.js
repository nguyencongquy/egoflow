import { el } from "./state.js";
import { renderCamera } from "./projections.js";

const METHODS = {
  linear: "Linear", auto: "Auto Hermite", dynamic: "Dynamic Multi-Anchor",
  c07_ma: "C07 Kinematic", c09_2a: "C09 GBDT · two anchors", c09_ma: "C09 GBDT · multiple anchors",
  v7_interval: "V7 · LiDAR interpolation", v6_forecast: "V6 · Offline forecast",
  hold: "Hold global position", cv: "Constant velocity", imm_adaptive: "Adaptive IMM (experimental)",
  wp4_2hz: "WP4 LiDAR 2 Hz (experimental)", wp4_20hz: "WP4 LiDAR 20 Hz (experimental)",
};

const HELP = {
  static: "Compare global and LiDAR centers as the sensor vehicle passes a nearly stationary truck.",
  bus: "Check both ends of the bus and the bottom of the box in LiDAR.",
  long_gap: "Inspect the suggested anchor and review the frames between anchors.",
  turn: "Compare Linear, Hermite, Dynamic, C07 and C09 with two anchors. Check the heading through the turn.",
  speed_change: "Check where the box drifts as the vehicle changes speed.",
  occlusion: "Follow the same object through sparse scans. Missing points alone cannot establish absence.",
  vru: "Small boxes and sparse points make IoU sensitive to errors. Identify frames to review.",
  forward: "Confirm F20 after F19. Forecasts use two past anchors and no future scans.",
  correction: "Compare reference anchors, edit a box, press K and rerun with saved anchors.",
};

function instructions(c) {
  if (c.outer_anchors?.length) return "Compare Dynamic Multi-Anchor, C07 or C09 using two and four reference anchors.";
  if (c.outside?.length) return "Outside at F4–F5. Review F0–F2 and F8–F13 separately.";
  if (c.kind === "forward" && c.cutoff !== 20) return `History ends at F${c.cutoff}.`;
  return HELP[c.kind];
}

function defaultMethod(c) {
  if (c.outer_anchors?.length) return "dynamic";
  if (c.methods[0].startsWith("v")) return c.methods[0];
  return c.cutoff == null ? "auto" : "cv";
}

const byId = id => document.getElementById(id);
const route = (token, mode) => `#/scenes/${encodeURIComponent(token)}?mode=${mode}`;
const display = value => value == null ? "—" : Number(value).toLocaleString("en-US", {maximumFractionDigits: 3});
const availableColors = {gt:"#73db9d", baseline:"#b0bbc6", prediction:"#55dced", anchor:"#ffd167"};

async function researchGet(path, signal) {
  const response = await fetch("/api/research"+path, {signal});
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || response.status);
  return data;
}

export const researchData = researchGet("").catch(() => null);

export class ResearchPanel {
  constructor(studio) {
    this.studio = studio;
    this.data = researchData;
    byId("research-run").addEventListener("click", () => this.compare());
    byId("research-oracle").addEventListener("click", () => this.oracle());
    byId("research-worst").addEventListener("click", () => this.jump(this.result?.worst_frame, true));
    for (const cb of document.querySelectorAll(".research-layers input")) {
      cb.addEventListener("input", () => this.renderFrame());
    }
    for (const id of ["research-input", "research-method", "research-outer"]) {
      byId(id).addEventListener("change", () => {
        this.updateOuter();
        this.request?.abort();
        this.request = this.result = null;
        byId("research-run").disabled = false;
        byId("research-result").textContent = "";
        byId("research-worst").hidden = true;
        byId("research-chart").hidden = true;
        this.renderFrame();
      });
    }
  }

  updateOuter() {
    const outer = byId("research-outer");
    const frames = this.case?.outer_anchors ?? [];
    const supported = ["dynamic", "c07_ma", "c09_ma"].includes(byId("research-method").value);
    outer.disabled = frames.length !== 2 || !supported || byId("research-input").value !== "seeded";
    outer.parentElement.hidden = outer.disabled;
    if (outer.disabled) outer.checked = false;
    byId("research-outer-label").textContent = `Add two outer anchors F${frames.join(" and F")}`;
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
    const anchors = this.benchmark ? (c.benchmark_anchors ?? c.anchors) : c.anchors;
    const suite = c.reference_source === "lidar_qc" ? "QC" : "Legacy";
    byId("research-summary").replaceChildren(
      el("p", {class:"research-case-title"},`${suite} ${c.id.replace(/^legacy-/, "")} · ${c.title}`),
      el("p", {},instructions(c)),
      el("p", {},`${c.scene} · ${c.category} · F${c.range[0]}–F${c.range[1]} · ${display(c.profile.range_seconds)} s`),
      el("p", {class:"research-note"},`Reference anchors · F${anchors.join(", F")} · ${c.track_id}`),
      el("div",{id:"research-runtime-meta"})
    );
    byId("research-mode-link").textContent = this.benchmark ? "Back to annotation" : "Compare algorithms";
    byId("research-mode-link").href = route(c.scene_token,this.benchmark ? "guide" : "benchmark");
    byId("research-anchors").replaceChildren(...anchors.map(i =>
      el("button",{class:"btn btn-xs",type:"button",onclick:()=>this.jump(i)},`Anchor F${i}`)));
    byId("research-method").replaceChildren(...c.methods.map(id=>el("option",{value:id},METHODS[id]||id)));
    byId("research-method").value = defaultMethod(c);
    byId("research-input").value = "seeded";
    byId("research-outer").checked = false;
    this.updateOuter();
    byId("research-result").textContent = "";
    byId("research-oracle-result").textContent = "";
    byId("research-oracle").hidden = c.cutoff != null || !!c.outside?.length;
    byId("research-run").disabled = false;
    byId("research-worst").hidden = true;
    document.querySelector('[data-lidar-mode="annotation"]').click();
    await this.jump(c.range[0]);
  }

  leave() {
    this.request?.abort();
    this.request = this.case = this.result = null;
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
    out.textContent = "Running on server…";
    const input = byId("research-input").value;
    const params = new URLSearchParams({method:byId("research-method").value,input,outer:String(byId("research-outer").checked)});
    try {
      const result = await researchGet(`/${this.case.id}?${params}`,request.signal);
      if (request !== this.request) return;
      this.result = result;
      const low = result.rows.find(r => r.frame === result.worst_frame)?.score?.iou_3d;
      const runtime = result.case_diagnostics.map(x=>x.refinement).filter(Boolean).join(", ");
      out.textContent = `${result.anchor_frames.length} anchors · F${result.anchor_frames.join(", F")} · ${result.scored}/${result.targets} frames scored · minimum IoU ${display(low)} · ${display(result.latency_ms)} ms${runtime ? " · "+runtime : ""}`;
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
    out.textContent = "Evaluating against references…";
    try {
      const value = await researchGet(`/${id}/oracle`);
      if (this.case?.id !== id || !this.benchmark) return;
      out.textContent = value.has_passing_pair ?
        `Retrospective · F${value.left_frame}–F${value.right_frame} · ${display(value.elapsed_s)} s · min IoU ${display(value.min_iou_3d)}.` :
        "Retrospective · no continuous interval reached 0.95.";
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
      const span = seg ? ` · ${display(seg.span_s)} s · ${Math.max(0,seg.end_frame-seg.start_frame-1)} intermediate frames` : "";
      meta.replaceChildren(
        el("p",{},`Requested: ${prov.method_requested || "—"} · Used: ${box?.attributes?.lidar_assist || box?.method_used || "—"}`),
        el("p",{},`Anchors: ${anchors.map(i=>"F"+i).join(", ") || "—"}${span}`),
        el("p",{},`Confidence: ${display(box?.attributes?.lidar_assist ? null : seg?.est_all_pass_prob_095)} · Review frame: ${seg?.suggested_review_frame == null ? "—" : "F"+seg.suggested_review_frame}`),
        ...(prov.fallback_reason ? [el("p",{},`Fallback: ${prov.fallback_reason}`)] : []),
        ...(seg?.suggested_review_frame == null ? [] : [el("button", {
          type:"button", class:"btn btn-xs", onclick:()=>this.jump(seg.suggested_review_frame,true),
        }, `Review F${seg.suggested_review_frame}`)]),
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
      byId("research-frame-report").textContent = row ? `F${row.frame} · ${row.status==="anchor" ? "Anchor excluded from scoring" :
        (row.score ? `IoU ${display(row.score.iou_3d)} · offset ${display(row.score.xyz_err_m)} m · ${method}` : "Insufficient evidence")}${fallback ? " · "+fallback : ""}${row.beyond_recommended_stop ? " · IMM stop threshold exceeded" : ""}` : "";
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
      const name = `F${row.frame} · ${iou == null ? status : "3D IoU "+display(iou)}${row.visibility===1?" · occluded":""}`;
      const marker = el("button",{type:"button",title:name,"aria-label":name,dataset:{frame:row.frame,state:status,visibility:row.visibility||0},
        onclick:()=>this.jump(row.frame,row.frame===this.result.worst_frame)},row.frame);
      marker.style.setProperty("--iou",Math.round((iou||0)*100)+"%");
      return marker;
    }));
  }
}
