import { fitLidarBox } from "./lidar-fit.js";
import {renderCamera, renderSections} from "./projections.js";
/* 3D Labeling Studio, Risk-Ranked Segment Review & QA/QC controller (#/scenes/<token>). */

import { api } from "./api.js";
import {
  appState,
  clearChildren,
  el,
  formatCategoryShort,
  formatDuration,
  formatElapsed,
  formatStatus,
  getClassColor,
  showToast,
  trackName,
  getClassDefaultSize,
} from "./state.js";
import { Lidar3DViewer } from "./viewer3d.js";
import { ResearchPanel } from "./research-panel.js";

const EDITABLE_STATUSES = new Set(["todo", "pre_labeled", "in_labeling", "rework"]);
const CUSTOM_OPTION_VALUE = "__custom__";
const SHORT_TAIL_KEY = "egoflow.short-tail";
const TAIL_REASONS = {
  needs_anchors: "Chưa đủ hai mốc đã xác nhận",
  disabled: "Đã tắt ở mốc cuối",
  unset: "Mốc cuối chưa có cấu hình",
  disconnected: "Hai mốc cuối bị ngắt bởi khoảng vắng",
  invalid_timestamps: "Timestamp hai mốc không hợp lệ",
  four_frames: "giới hạn 4 khung",
  anchor_gap: "khoảng cách hai mốc",
  two_seconds: "giới hạn 2 giây",
  scene_end: "cuối cảnh",
  track_end: "cuối track",
  absence: "khoảng vắng",
  obstructed: "Các khung dự đoán đã có hộp hoặc đã xóa",
};

function compactFrameRanges(frames) {
  const ranges = [];
  for (const frame of frames) {
    const last = ranges.at(-1);
    if (last && frame === last[1] + 1) last[1] = frame;
    else ranges.push([frame, frame]);
  }
  return ranges.map(([start, end]) => start === end ? `F${start}` : `F${start}–F${end}`).join(", ");
}

function lidarRotationAtYaw(box, yawDeg) {
  const [w, x, y, z] = box.rotation_lidar_wxyz;
  const half = (yawDeg - box.yaw_lidar_deg) * Math.PI / 360;
  const c = Math.cos(half);
  const s = Math.sin(half);
  return [c * w - s * z, c * x - s * y, c * y + s * x, c * z + s * w];
}

export class StudioController {
  constructor() {
    this.sceneToken = null;
    this.sceneData = null;
    this.frameData = null;
    this.segmentsData = { segments: [], summary: {}, intermediate_proposals: [], reid_candidates: [] };
    this.qcData = { warnings: [], summary: { total: 0 } };
    this.frameIndex = 0;
    this.draftBox = null;
    this.draftDirty = false;
    this.previewDismissed = false;
    this.visibleHoldKey = null;
    this.savingBox = false;
    this.selectedTrackId = null;
    this.classFilter = "all";
    this.tool = "select";
    this.leftTab = "tracks";
    this.playTimer = null;
    this.frameAbort = null;
    this.pendingPin = null;
    this.exportFmt = "standard";
    this.lastExport = null;
    this._trackModalOp = null;
    this._reasonAction = null;

    this.viewer3d = null;
    this.lidarMode = "overview";
    this.research = new ResearchPanel(this);
    this._bindEvents();
  }

  _bindEvents() {
    document.querySelectorAll(".rail-tab[data-rail]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._switchLeftTab(btn.dataset.rail);
      });
    });

    document.getElementById("class-filter-select")?.addEventListener("change", (ev) => {
      this.classFilter = ev.target.value || "all";
      this._applyFrameDisplayFilters();
      this._renderTrackList();
      this._renderTimeline();
    });

    document.getElementById("track-filter-input")?.addEventListener("input", () => {
      this._renderTrackList();
    });

    document.querySelectorAll("[data-tool]").forEach((btn) => {
      btn.addEventListener("click", () => this.setTool(btn.dataset.tool));
    });

    this._bindLidarControls();

    document.getElementById("btn-prev-frame")?.addEventListener("click", () => this.stepFrame(-1));
    document.getElementById("btn-next-frame")?.addEventListener("click", () => this.stepFrame(1));
    document.getElementById("btn-play-toggle")?.addEventListener("click", () => this.togglePlay());
    for (const id of ["rgb-boxes","rgb-points"]) {
      document.getElementById(id).onchange = () => renderCamera(this,this._selectedFrameBox());
    }
    document.getElementById("zoom-out").onclick = () => {
      this.largeCamera = null;
      renderCamera(this, this._selectedFrameBox());
    };
    document.getElementById("btn-reset-cam")?.addEventListener("click", () => this._resetCameras());
    document.getElementById("btn-focus-box")?.addEventListener("click", () => this._focusSelected());
    document.getElementById("btn-undo")?.addEventListener("click", () => this._handleUndo());
    document.getElementById("btn-conflict-reload")?.addEventListener("click", () => {
      if (this.allowNavigation()) this.reloadAll();
    });
    document.getElementById("btn-retry-frame").addEventListener("click", () => this.loadFrame(this.frameIndex));

    document.getElementById("btn-discover-intermediate")?.addEventListener("click", () => {
      if (window.confirm("Tạo gợi ý chưa phân lớp trên toàn cảnh? Cây và công trình có thể tạo nhiều hộp sai.")) {
        this._runTrackOp({ op: "discover_intermediate" });
      }
    });
    document.getElementById("btn-accept-frame-prelabels")?.addEventListener("click", () =>
      window.confirm("Chuyển toàn bộ gợi ý của khung này thành mốc?") && this._runTrackOp({ op: "accept_prelabels", scope: "frame", frame_index: this.frameIndex }),
    );
    document.getElementById("btn-accept-scene-prelabels")?.addEventListener("click", () =>
      window.confirm("Chuyển gợi ý trên toàn cảnh thành mốc?") && this._runTrackOp({ op: "accept_prelabels", scope: "scene", keyframe_stride: 1 }),
    );

    // Scoped batch approval preview & apply
    document.getElementById("btn-batch-preview")?.addEventListener("click", () => this._runBatchReview(true));
    document.getElementById("btn-batch-apply")?.addEventListener("click", () => this._runBatchReview(false));

    const bindAutoInterp = (id) => {
      document.getElementById(id)?.addEventListener("change", (ev) =>
        this._updateSettings({ auto_interpolate: ev.target.checked }),
      );
    };
    bindAutoInterp("toggle-auto-interp");
    bindAutoInterp("toggle-auto-interp-active");

    const bindCurveMode = (id) => {
      document.getElementById(id)?.addEventListener("change", (ev) =>
        this._updateSettings({ curve_mode: ev.target.value }),
      );
    };
    bindCurveMode("select-curve-mode");
    bindCurveMode("select-curve-mode-active");

    document.getElementById("insp-class")?.addEventListener("change", (ev) => {
      const val = ev.target.value;
      const customWrap = document.getElementById("insp-custom-class-wrap");
      if (customWrap) customWrap.hidden = val !== CUSTOM_OPTION_VALUE;
    });

    document.getElementById("insp-visibility")?.addEventListener("change", (ev) => {
      const warn = document.getElementById("insp-visibility-warn");
      if (warn) warn.hidden = ev.target.value !== "unknown";
    });

    document.getElementById("inspector-form").addEventListener("input", () => this._readDraftFields());
    document.getElementById("inspector-form").addEventListener("submit", (event) => event.preventDefault());
    document.getElementById("btn-cancel-draft").addEventListener("click", () => this.cancelDraft());
    addEventListener("egoflow-rear", (event) => {
      this.rearSection = event.detail;
      if (this.frameData) renderSections(this, this._selectedFrameBox());
    });
    addEventListener("egoflow-keyframe", (event) => this._jumpKeyframe(event.detail));
    document.getElementById("view-studio").addEventListener("egoflow-jump", (event) => { document.activeElement?.blur(); this.loadFrame(event.detail); });
    addEventListener("beforeunload", (event) => {
      if (this.draftDirty || this.savingBox) {
        event.preventDefault();
        event.returnValue = true;
      }
    });

    document.getElementById("btn-confirm-keyframe")?.addEventListener("click", () => this._confirmKeyframe());
    document.getElementById("btn-end-track-here").addEventListener("click", () => this._endTrackHere());
    document.getElementById("btn-fit-points").onclick=()=>this._fitDraft(false);
    document.getElementById("btn-fit-ground").onclick=()=>this._fitDraft(true);
    document.getElementById("btn-compare-fit").onclick=()=>this._compareFit();
    document.getElementById("btn-track-occluded").onclick=()=>this._toggleOccluded();
    document.getElementById("btn-track-outside").onclick=()=>this._outside();
    document.getElementById("btn-next-anchor").onclick=()=>this._openAnchorDraft();
    const shortTail = document.getElementById("enable-short-tail");
    shortTail.checked = localStorage.getItem(SHORT_TAIL_KEY) !== "false";
    shortTail.onchange = () => localStorage.setItem(SHORT_TAIL_KEY, String(shortTail.checked));
    document.getElementById("btn-restore-box").onclick=()=>this._runTrackOp({
      op:"clear_absence",track_id:this.selectedTrackId,start_frame:this.frameIndex,only_deleted:true,
    });
    document.getElementById("btn-timeline-detail").onclick=e=>{
      e.currentTarget.setAttribute("aria-expanded",String(e.currentTarget.closest("footer").classList.toggle("expanded")));
    };
    for (const id of ["section-axes","section-depth"])
      document.getElementById(id).onchange=()=>renderSections(this,this._selectedFrameBox());
    document.getElementById("btn-delete-box")?.addEventListener("click", () => this._deleteCurrentBox());
    document.getElementById("btn-prop-fwd")?.addEventListener("click", () => this._propagate("forward"));
    document.getElementById("btn-prop-back")?.addEventListener("click", () => this._propagate("backward"));

    document.getElementById("btn-op-accept-segment")?.addEventListener("click", () => {
      if (!this.selectedTrackId) return;
      const seg = this._findSegmentForTrackAtFrame(this.selectedTrackId, this.frameIndex);
      this._runTrackOp({
        op: "accept_segment",
        track_id: this.selectedTrackId,
        start_frame: seg ? seg.start_frame : undefined,
        end_frame: seg ? seg.end_frame : undefined,
      });
    });
    document.getElementById("btn-op-reject-box")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "reject_box", track_id: this.selectedTrackId, frame_index: this.frameIndex });
      }
    });
    document.getElementById("btn-op-mark-absence")?.addEventListener("click", () => this._openAbsenceModal());
    document.getElementById("btn-op-clear-absence")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "clear_absence", track_id: this.selectedTrackId });
      }
    });
    document.getElementById("btn-op-resolve-reid")?.addEventListener("click", () => this._openReidModal());
    document.getElementById("btn-op-accept-track")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "accept_prelabels", scope: "track", track_id: this.selectedTrackId });
      }
    });
    document.getElementById("btn-op-sync-size")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "sync_size", track_id: this.selectedTrackId, frame_index: this.frameIndex });
      }
    });
    document.getElementById("btn-op-interp")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "interpolate", track_id: this.selectedTrackId });
      }
    });
    document.getElementById("btn-op-trunc-after")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "truncate", track_id: this.selectedTrackId, frame_index: this.frameIndex, direction: "after" });
      }
    });
    document.getElementById("btn-op-trunc-before")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "truncate", track_id: this.selectedTrackId, frame_index: this.frameIndex, direction: "before" });
      }
    });
    document.getElementById("btn-op-delete-track")?.addEventListener("click", () => {
      if (this.selectedTrackId) {
        this._runTrackOp({ op: "delete_track", track_id: this.selectedTrackId });
      }
    });

    document.getElementById("btn-op-split")?.addEventListener("click", () => this._openTrackModal("split"));
    document.getElementById("btn-op-merge")?.addEventListener("click", () => this._openTrackModal("merge"));

    document.getElementById("form-absence")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this.selectedTrackId) return;
      const sf = Number(document.getElementById("absence-start").value);
      const ef = Number(document.getElementById("absence-end").value);
      const reason = document.getElementById("absence-reason").value || "occluded";
      const note = document.getElementById("absence-note").value.trim();
      document.getElementById("dialog-absence")?.close();
      await this._runTrackOp({
        op: "mark_absence",
        track_id: this.selectedTrackId,
        start_frame: sf,
        end_frame: ef,
        reason,
        note,
      });
    });

    document.getElementById("form-reid")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this.selectedTrackId) return;
      const targetId = document.getElementById("reid-target-select").value;
      const action = document.getElementById("reid-action-select").value || "merge";
      if (!targetId) return;
      document.getElementById("dialog-reid")?.close();
      await this._runTrackOp({
        op: "resolve_reid",
        track_id: this.selectedTrackId,
        target_track_id: targetId,
        action,
      });
    });

    document.getElementById("form-track-modal")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this.selectedTrackId || !this._trackModalOp) return;
      if (this._trackModalOp === "split") {
        const newId = document.getElementById("track-modal-new-id").value.trim() || null;
        document.getElementById("dialog-track-modal")?.close();
        await this._runTrackOp({
          op: "split",
          track_id: this.selectedTrackId,
          frame_index: this.frameIndex,
          new_track_id: newId,
        });
      } else if (this._trackModalOp === "merge") {
        const targetId = document.getElementById("track-modal-merge-select").value;
        if (!targetId) return;
        document.getElementById("dialog-track-modal")?.close();
        await this._runTrackOp({
          op: "merge",
          track_id: this.selectedTrackId,
          target_track_id: targetId,
        });
      }
    });

    // QA & QC
    document.getElementById("btn-run-qc-points")?.addEventListener("click", () => this._refreshQc(true));
    document.getElementById("btn-new-issue")?.addEventListener("click", () => this._openIssueModalWithPin(null, null));

    document.getElementById("form-issue")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this.sceneData || !this.allowNavigation()) return;
      const payload = {
        base_revision: this.sceneData.scene.revision,
        frame_index: Number(document.getElementById("issue-frame").value),
        track_id: document.getElementById("issue-track").value.trim() || null,
        issue_type: document.getElementById("issue-type").value,
        severity: document.getElementById("issue-severity").value,
        comment: document.getElementById("issue-comment").value.trim(),
        pin_lidar_x: this.pendingPin ? this.pendingPin[0] : null,
        pin_lidar_y: this.pendingPin ? this.pendingPin[1] : null,
      };
      try {
        await api.createIssue(this.sceneToken, payload);
        this.pendingPin = null;
        document.getElementById("dialog-issue")?.close();
        this.setTool("select");
        showToast("QA issue created.", "ok");
        await this.reloadAll();
      } catch (err) {
        this._handleApiError(err);
      }
    });

    document.getElementById("form-reason")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this._reasonAction || !this.sceneData) return;
      const reason = document.getElementById("reason-input").value.trim();
      document.getElementById("dialog-reason")?.close();
      await this._executeWorkflow(this._reasonAction, reason);
    });

    // Audit & Export
    document.getElementById("btn-open-audit")?.addEventListener("click", () => this._openAuditDialog());
    document.getElementById("btn-open-export")?.addEventListener("click", () => this._openExportDialog());

    document.querySelectorAll("[data-export-fmt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.exportFmt = btn.dataset.exportFmt;
        document.querySelectorAll("[data-export-fmt]").forEach((b) => {
          b.classList.toggle("is-active", b === btn);
        });
        this._loadExportPreview();
      });
    });

    document.getElementById("btn-export-copy")?.addEventListener("click", async () => {
      if (!this.lastExport) return;
      try {
        await navigator.clipboard.writeText(JSON.stringify(this.lastExport.payload, null, 2));
        showToast("Copied export JSON.", "ok");
      } catch (_e) {
        showToast("Clipboard unavailable.", "error");
      }
    });

    document.getElementById("btn-export-download")?.addEventListener("click", () => {
      if (!this.lastExport || !this.sceneData) return;
      const blob = new Blob([JSON.stringify(this.lastExport.payload, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${this.sceneData.scene.name}_${this.exportFmt}.json`;
      a.click();
      URL.revokeObjectURL(url);
    });

    document.getElementById("btn-export-release")?.addEventListener("click", async () => {
      if (!this.sceneData) return;
      try {
        const res = await api.releaseScene(this.sceneToken, {
          format: this.exportFmt,
          base_revision: this.sceneData.scene.revision,
        });
        this.lastExport = res;
        showToast(`Released export (${res.sha256.slice(0, 10)}).`, "ok");
        await this.reloadAll();
        this._renderExportDialogPayload();
      } catch (err) {
        this._handleApiError(err);
      }
    });

    // Global keyboard shortcuts (strictly disabled when typing or dialog open)
    window.addEventListener("keydown", (ev) => {
      if (!this.sceneToken) return;
      const active = document.activeElement;
      if (
        active &&
        ((active.tagName === "INPUT" && !(active.type === "checkbox" && ev.key.toLowerCase() === "k")) ||
          active.tagName === "TEXTAREA" ||
          active.tagName === "SELECT" ||
          active.isContentEditable)
      ) {
        return;
      }
      if (document.querySelector("dialog[open], #workspace-settings:popover-open, #lidar-settings:popover-open")) return;
      if (ev.key === "Escape" && this.tool !== "select") {
        this.setTool("select");
        return;
      }
      if (ev.key === "Escape" && (this.draftDirty || this._selectedFrameBox()?.source === "preview")) {
        ev.preventDefault();
        this.cancelDraft();
        return;
      }

      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "z") {
        ev.preventDefault();
        this._handleUndo();
        return;
      }

      const key = ev.key.toLowerCase();
      if (key === "a" || ev.key === "ArrowLeft") {
        ev.preventDefault();
        this.stepFrame(-1);
      } else if (key === "d" || ev.key === "ArrowRight") {
        ev.preventDefault();
        this.stepFrame(1);
      } else if (key === "[") {
        ev.preventDefault();
        this._jumpKeyframe(-1);
      } else if (key === "]") {
        ev.preventDefault();
        this._jumpKeyframe(1);
      } else if (key === "q") {
        ev.preventDefault();
        this._toggleOccluded();
      } else if (key === "o") {
        ev.preventDefault();
        this._outside();
      } else if (ev.key === " ") {
        ev.preventDefault();
        this.togglePlay();
      } else if (key === "v") {
        this.setTool("select");
      } else if (key === "n") {
        this.setTool("draw");
      } else if (key === "i") {
        this.setTool("pin");
      } else if (key === "w") {
        this._propagate("forward");
      } else if (key === "s") {
        this._propagate("backward");
      } else if (key === "r") {
        this._resetCameras();
      } else if (key === "k") {
        if (this.selectedTrackId && this.frameData && this._isEditable() && !ev.repeat) {
          ev.preventDefault();
          if (this._selectedFrameBox()) this._confirmKeyframe();
          else if (!this._frameTrackAbsence()) this._openAnchorDraft();
        }
      } else if (ev.key === "Delete" || ev.key === "Backspace") {
        if (this._selectedFrameBox()) {
          ev.preventDefault();
          this._deleteCurrentBox();
        }
      }
    });
  }

  _switchLeftTab(tabName) {
    this.leftTab = tabName;
    document.querySelectorAll(".rail-tab[data-rail]").forEach((b) => {
      const active = b.dataset.rail === tabName;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
    });
    document.getElementById("panel-tracks").hidden = tabName !== "tracks";
    document.getElementById("panel-classes").hidden = tabName !== "classes";
    document.getElementById("panel-segments").hidden = tabName !== "segments";
    document.getElementById("panel-qa").hidden = tabName !== "qa";
  }

  async enter(sceneToken) {
    if (this.sceneToken !== sceneToken) {
      this.stopPlay();
      this.frameAbort?.abort();
      this.frameData = null;
      this.viewer3d?.resetScene();
      document.getElementById("rgb-grid").replaceChildren();
      renderSections(this, null);
      document.getElementById("lidar-preset").value = "perspective";
    }
    this.largeCamera = null;
    this._clearDraft();
    this.sceneToken = sceneToken;
    this.previewDismissed = false;
    this.frameIndex = [12,20,10,21,0,14,19,13][Number(sceneToken.slice(-2))-1]??0;
    document.getElementById("enable-short-tail").checked=false;
    const timer=document.getElementById("pilot-state");
    timer.textContent="Đo phiên";
    timer.onclick=async()=>{
      if(this.draftDirty||this.savingBox)return alert("Xử lý nháp trước khi đo.");
      let start=timer.textContent!=="Kết thúc đo";
      timer.disabled=true;
      if(await this._event(start?"start":"finish"))timer.textContent=start?"Kết thúc đo":"Đã ghi phiên";
      timer.disabled=false;
    };
    this.selectedTrackId = null;
    this.classFilter = "all";
    this._populateClassSelect();
    this.initViewer();
    this.setTool("select");
    document.getElementById("studio-crumb").hidden = false;
    document.getElementById("studio-workflow-actions").hidden = false;
    await this.reloadAll();
    await this.research.enter(sceneToken);
  }

  leave() {
    this.research.leave();
    this.stopPlay();
    this.frameAbort?.abort();
    this.sceneToken = null;
    this.sceneData = null;
    this.frameData = null;
    this.segmentsData = { segments: [], summary: {}, intermediate_proposals: [], reid_candidates: [] };
    document.getElementById("studio-crumb").hidden = true;
    document.getElementById("studio-workflow-actions").hidden = true;
    if (this.viewer3d) {
      this.viewer3d.clearFrame();
      this.viewer3d.dispose();
      this.viewer3d = null;
      const mount = document.getElementById("three-mount");
      if (mount) clearChildren(mount);
    }
  }

  _populateClassSelect(extraCategories = []) {
    const sel = document.getElementById("insp-class");
    if (!sel) return;
    const prevVal = sel.value;
    clearChildren(sel);

    const natives = appState.taxonomy?.native_categories || [];
    const vehicles = [];
    const vrus = [];
    const movableStatic = [];
    const others = [];

    for (const nat of natives) {
      const cat = nat.nuscenes_category || nat.name;
      if (cat.startsWith("vehicle.bicycle") || cat.startsWith("vehicle.motorcycle") || cat.startsWith("human.") || cat === "animal") {
        vrus.push(nat);
      } else if (cat.startsWith("vehicle.")) {
        vehicles.push(nat);
      } else if (cat.startsWith("movable_object.") || cat.startsWith("static_object.")) {
        movableStatic.push(nat);
      } else {
        others.push(nat);
      }
    }

    const addGroup = (label, items) => {
      if (!items.length) return;
      const grp = el("optgroup", { label });
      for (const item of items) {
        const val = item.nuscenes_category || item.name;
        grp.appendChild(el("option", { value: val }, item.label || val));
      }
      sel.appendChild(grp);
    };

    if (natives.length > 0) {
      addGroup("Vehicles", vehicles);
      addGroup("VRUs / Pedestrians & Animals", vrus);
      addGroup("Movable & Static Objects", movableStatic);
      if (others.length) addGroup("Other Native", others);
    } else {
      addGroup("Classes", appState.taxonomy?.classes || []);
    }

    const draw = document.getElementById("draw-class");
    const prev = draw.value || "vehicle.car";
    draw.replaceChildren(...Array.from(sel.children, group => group.cloneNode(true)));
    if ([...draw.options].some(o => o.value === prev)) draw.value = prev;
    const list = document.getElementById("class-list");
    const counts = this.sceneData?.class_counts_scene || {};
    list.replaceChildren(...Array.from(draw.options, option =>
      el("button", {
        type: "button", title: option.value, "aria-pressed": String(option.selected),
        onclick: () => {
          draw.value = option.value;
          draw.dispatchEvent(new Event("change"));
          this._switchLeftTab("tracks");
        },
      }, el("span", {class:"track-dot", style:"background:"+getClassColor(option.value)}),
      option.textContent, el("small", {}, String(counts[option.value] || 0)))));
    draw.style.borderLeft = "6px solid "+getClassColor(draw.value);
    draw.onchange = () => {
      draw.style.borderLeftColor=getClassColor(draw.value);
      Array.from(list.children).forEach((button,i) => button.setAttribute("aria-pressed", String(i === draw.selectedIndex)));
      draw.blur();
    };

    const coarseGrp = el("optgroup", { label: "Coarse Detector Labels" });
    coarseGrp.appendChild(el("option", { value: "pedestrian" }, "Pedestrian — Coarse (pedestrian)"));
    coarseGrp.appendChild(el("option", { value: "bus" }, "Bus — Coarse (bus)"));
    coarseGrp.appendChild(el("option", { value: "proposal.class_agnostic" }, "Class-Agnostic Proposal"));
    sel.appendChild(coarseGrp);

    const customGrp = el("optgroup", { label: "Custom / Future Category" });
    const knownVals = new Set([...sel.options].map((o) => o.value));
    for (const extra of extraCategories) {
      if (extra && !knownVals.has(extra)) {
        customGrp.appendChild(el("option", { value: extra }, extra));
        knownVals.add(extra);
      }
    }
    customGrp.appendChild(el("option", { value: CUSTOM_OPTION_VALUE }, "+ Custom category..."));
    sel.appendChild(customGrp);

    if (prevVal && [...sel.options].some((o) => o.value === prevVal)) {
      sel.value = prevVal;
    } else {
      sel.value = "vehicle.car";
    }
  }

  _populateClassFilterSelects() {
    const counts = this.sceneData?.class_counts_scene || {};
    const categories = Object.keys(counts).sort();
    const totalTracks = this.sceneData?.tracks?.length || 0;

    const trackSel = document.getElementById("class-filter-select");
    if (trackSel) {
      const prev = this.classFilter;
      clearChildren(trackSel);
      trackSel.appendChild(el("option", { value: "all" }, `Mọi loại (${totalTracks} vật thể)`));
      for (const cat of categories) {
        const tag =
          cat === "proposal.class_agnostic"
            ? " [Chưa phân lớp]"
            : cat === "pedestrian" || cat === "bus"
              ? " [COARSE]"
              : "";
        trackSel.appendChild(el("option", { value: cat }, `${cat}${tag} (${counts[cat]})`));
      }
      if (prev !== "all" && !categories.includes(prev)) {
        this.classFilter = "all";
      }
      trackSel.value = this.classFilter;
    }

    const batchSel = document.getElementById("batch-filter-class");
    if (batchSel) {
      const prevB = batchSel.value || "all";
      clearChildren(batchSel);
      batchSel.appendChild(el("option", { value: "all" }, "All classes"));
      for (const cat of categories) {
        batchSel.appendChild(el("option", { value: cat }, `${cat} (${counts[cat]})`));
      }
      batchSel.value = [...batchSel.options].some((o) => o.value === prevB) ? prevB : "all";
    }

    // Ensure any custom categories present in scene are selectable in Inspector
    this._populateClassSelect(categories);
  }

  _bindLidarControls() {
    const byId = id => document.getElementById(id);
    addEventListener("egoflow-zoom", ({detail: {pane, factor}}) => {
      if (pane === "main") this.viewer3d?.zoom(factor);
      else if (pane === "rgb") byId("rgb-grid").querySelector("canvas")?.zoomBy?.(factor);
      else byId("pane-" + pane).querySelector("canvas")?.zoomBy?.(factor);
    });
    for (const button of document.querySelectorAll("[data-lidar-mode]")) {
      button.addEventListener("click", () => {
        this.lidarMode = button.dataset.lidarMode;
        for (const option of document.querySelectorAll("[data-lidar-mode]")) {
          option.setAttribute("aria-pressed", String(button === option));
        }
        byId("lidar-box-toggle").hidden = this.lidarMode === "annotation";
        this._syncLidarSettings();
      });
    }
    for (const button of document.querySelectorAll("[data-lidar-rotate]")) {
      button.addEventListener("click", () => this.viewer3d?.rotate(Number(button.dataset.lidarRotate)));
    }
    byId("lidar-preset").addEventListener("change", event => this.viewer3d?.setPreset(event.target.value));
    byId("lidar-reset").addEventListener("click", () => this._resetCameras());
    byId("lidar-focus").addEventListener("click", () => this._focusSelected());
    for (const id of ["lidar-ego", "lidar-overview-boxes", "lidar-color", "lidar-size", "lidar-brightness", "lidar-dim", "lidar-free-orbit"]) {
      byId(id).addEventListener("input", () => this._syncLidarSettings());
    }
    const canvasPane = byId("three-wrap");
    const fullscreen = byId("lidar-fullscreen");
    fullscreen.hidden = !document.fullscreenEnabled;
    fullscreen.addEventListener("click", async () => {
      try {
        if (document.fullscreenElement === canvasPane) await document.exitFullscreen();
        else await canvasPane.requestFullscreen();
      } catch (_error) {
        showToast("Không mở được toàn màn hình. Hãy dùng nút phóng to ô LiDAR.", "error");
      }
    });
    document.addEventListener("fullscreenchange", () => {
      const active = document.fullscreenElement === canvasPane;
      const title = active ? "Thoát toàn màn hình LiDAR" : "Toàn màn hình LiDAR";
      fullscreen.setAttribute("aria-pressed", String(active));
      fullscreen.setAttribute("aria-label", title);
      fullscreen.title = title;
      this.viewer3d?.resize();
    });
  }

  _syncLidarSettings() {
    const byId = id => document.getElementById(id);
    this.viewer3d?.setDisplay(this.lidarMode, byId("lidar-overview-boxes").checked);
    this.viewer3d?.configure({
      color: byId("lidar-color").value,
      size: byId("lidar-size").valueAsNumber,
      brightness: byId("lidar-brightness").valueAsNumber,
      freeOrbit: byId("lidar-free-orbit").checked,
      dim: byId("lidar-dim").checked,
      ego: byId("lidar-ego").checked,
    });
  }

  initViewer() {
    if (!this.viewer3d) {
      this.viewer3d = new Lidar3DViewer(
        document.getElementById("three-mount"),
        document.getElementById("three-fallback"),
        (id, focus) => {
          if (!this._selectTrack(id)) return;
          if (focus) this._focusSelected();
        },
        document.getElementById("lidar-rgb-status"),
      );
      this._syncLidarSettings();
    }
    this.viewer3d.setVisible(true);
  }

  setTool(tool) {
    if (tool !== "select") {
      if (!this.allowNavigation()) return;
      if (tool === "draw" && ["todo","pre_labeled"].includes(this.sceneData?.scene.status)) {
        showToast("Bấm Nhận cảnh trước khi vẽ.", "error");
        return;
      }
      if (tool === "draw" && !this._isEditable()) return;
      this.stopPlay();
      this._showLidar();
      document.querySelector('[data-lidar-mode="annotation"]').click();
    }
    const category = document.getElementById("draw-class");
    this.viewer3d?.setTool(tool, () => getClassDefaultSize(category.value),
      geometry => this._createDrawnBox(geometry, category.value),
      (x,y) => { this.setTool("select"); this._openIssueModalWithPin(x,y); });
    document.getElementById("draw-hint").hidden = tool !== "draw";
    this.tool = tool;
    document.querySelectorAll("[data-tool]").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.tool === tool);
    });
  }

  _frameBoxes() {
    const boxes = [...(this.frameData?.boxes || [])];
    for (const preview of this.frameData?.previews || []) {
      const selected = preview.track_id === this.selectedTrackId;
      if (selected ? !this.previewDismissed && this._isEditable() : preview.method_used === "sample_scan_match") {
        boxes.push(preview);
      }
    }
    if (this.draftBox?.isNew) return [...boxes, this.draftBox];
    return this.draftBox ? [...boxes.filter(box=>box.track_id!==this.draftBox.track_id),this.draftBox] : boxes;
  }

  _filteredFrameBoxes() {
    const boxes = this._frameBoxes();
    if (this.classFilter === "all") return boxes;
    return boxes.filter((b) => (b.nuscenes_category || b.class_name) === this.classFilter);
  }

  _filteredSceneTracks() {
    const tracks = this.sceneData?.tracks || [];
    const textFilter = (document.getElementById("track-filter-input")?.value || "").trim().toLowerCase();
    return tracks.filter((t) => {
      if (this.classFilter !== "all") {
        if ((t.nuscenes_category || t.class_name) !== this.classFilter) {
          return false;
        }
      }
      if (textFilter) {
        return (
          trackName(t).toLowerCase().includes(textFilter) || t.track_id.toLowerCase().includes(textFilter) ||
          t.class_name.toLowerCase().includes(textFilter) ||
          (t.nuscenes_category || "").toLowerCase().includes(textFilter)
        );
      }
      return true;
    });
  }

  _applyFrameDisplayFilters() {
    if (!this.frameData) return;
    if (this.fitCompare && this.fitCompare.after!==this.draftBox &&
        (!this.fitCompare.showBefore || this.fitCompare.before.draft!==this.draftBox || this.fitCompare.after.track_id!==this.selectedTrackId)) {
      this.fitCompare=null;
      document.getElementById("btn-compare-fit").hidden=true;
      document.getElementById("fit-info").textContent="";
    }
    this._renderGuidance();
    const visibleBoxes = this._filteredFrameBoxes();
    if (this.viewer3d) this.viewer3d.onObserve = point => {
      this.sectionCenter = point; this.sectionView=null; renderSections(this,this._selectedFrameBox());
    };
    this.viewer3d?.setFrameData({
      points: this.frameData.points_xyz,
      boxes: visibleBoxes,
      selectedTrackId: this.selectedTrackId,
      sceneToken: this.sceneToken,
      frame: this.frameData.frame,
    });
    const hold = visibleBoxes.find(box => box.track_id === this.selectedTrackId &&
      box.source === "preview" && box.method_used === "hold");
    const holdKey = hold ? `${this.sceneToken}:${this.frameIndex}:${hold.track_id}` : null;
    if (hold && holdKey !== this.visibleHoldKey) this.viewer3d?.revealPreview(hold);
    this.visibleHoldKey = holdKey;
    this.research.renderFrame();
    this._renderCounters();
  }

  _renderCounters() {
    const stored = this.frameData?.boxes || [];
    const allFrameBoxes = stored.length;
    const visFrameBoxes = this.classFilter === "all" ? allFrameBoxes :
      stored.filter(box => (box.nuscenes_category || box.class_name) === this.classFilter).length;
    const totalTracks = this.sceneData?.tracks?.length || 0;
    const filteredTracks = this._filteredSceneTracks().length;

    const visEl = document.getElementById("counter-visible-frame");
    const trkEl = document.getElementById("counter-scene-tracks");
    if (visEl) visEl.textContent = `Khung này: ${visFrameBoxes} / ${allFrameBoxes}`;
    if (trkEl) trkEl.textContent = `Cả cảnh: ${filteredTracks} / ${totalTracks}`;

    const tlCount = document.getElementById("timeline-box-count");
    if (tlCount) {
      tlCount.textContent = `Khung này: ${visFrameBoxes} / ${allFrameBoxes} · Vật thể: ${filteredTracks} / ${totalTracks}`;
    }
  }

  async reloadAll() {
    if (!this.sceneToken) return;
    const sceneToken = this.sceneToken;
    try {
      document.getElementById("conflict-banner").hidden = true;
      const [scData, qcRes, segRes] = await Promise.all([
        api.getScene(this.sceneToken),
        api.runQc(this.sceneToken, false),
        api.getSegments(this.sceneToken),
      ]);
      if (sceneToken !== this.sceneToken) return;
      this.sceneData = scData;
      scData.tracks.forEach(trackName);
      this.qcData = qcRes;
      this.segmentsData = segRes;
      if (this.frameIndex >= scData.scene.frame_count) {
        this.frameIndex = Math.max(0, scData.scene.frame_count - 1);
      }
      this._populateClassFilterSelects();
      this._renderSceneChrome();
      await this.loadFrame(this.frameIndex, true);
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async loadFrame(idx, fromSave = false) {
    if (!this.sceneToken || !this.sceneData || (!fromSave && !this.allowNavigation())) return;
    this.frameIndex = Math.max(0, Math.min(this.sceneData.scene.frame_count - 1, idx));
    this.previewDismissed = false;
    const clamped = this.frameIndex;
    const sceneToken = this.sceneToken;
    this.frameAbort?.abort();
    this.frameAbort = new AbortController();
    const request = this.frameAbort;
    this.frameData = null;
    this.fitCompare=null;
    document.getElementById("btn-compare-fit").hidden=true;
    document.getElementById("fit-info").textContent="";
    this.viewer3d?.setFrameData({});
    document.getElementById("rgb-grid").replaceChildren();
    renderSections(this, null);
    this._renderInspector();
    const loading = document.getElementById("frame-message");
    loading.hidden = false;
    loading.firstElementChild.textContent = `Đang tải F${clamped}…`;
    document.getElementById("btn-retry-frame").hidden = true;

    try {
      const data = await api.getFrame(sceneToken, clamped, {stride: 1, signal: request.signal});
      if (request !== this.frameAbort || sceneToken !== this.sceneToken) return;
      this.frameData = data;
      loading.hidden = true;
      if (!this.selectedTrackId && this.sceneData.tracks?.length===1 && this.sceneData.tracks[0].keyframe_count) {
        this.selectedTrackId=this.sceneData.tracks[0].track_id;
      } else if (!this.selectedTrackId && data.frame.camera_channels.length && data.boxes.length) {
        this.selectedTrackId = data.boxes[0].track_id;
      }
      this._applyFrameDisplayFilters();
      this._renderTrackList();
      this._renderTimeline();
      this._renderInspector();
      this._renderPrelabelButtons();
    } catch (err) {
      if (err.name === "AbortError" || request !== this.frameAbort) return;
      loading.firstElementChild.textContent = `Không tải được F${clamped}.`;
      document.getElementById("btn-retry-frame").hidden = false;
      this._handleApiError(err);
    }
  }

  stepFrame(delta) {
    if (!this.sceneData) return;
    const next = Math.max(
      0,
      Math.min(this.sceneData.scene.frame_count - 1, this.frameIndex + delta),
    );
    if (next !== this.frameIndex) {
      this.loadFrame(next);
    }
  }

  togglePlay() {
    if (this.playTimer) {
      this.stopPlay();
      return;
    }
    const btn = document.getElementById("btn-play-toggle");
    if (btn) btn.textContent = "Dừng";
    if (!this.allowNavigation()) return;
    this.playTimer = window.setInterval(() => {
      if (!this.sceneData) return;
      const next = (this.frameIndex + 1) % this.sceneData.scene.frame_count;
      this.loadFrame(next);
    }, 320);
  }

  stopPlay() {
    if (this.playTimer) {
      window.clearInterval(this.playTimer);
      this.playTimer = null;
    }
    const btn = document.getElementById("btn-play-toggle");
    if (btn) btn.textContent = "Phát";
  }

  _jumpKeyframe(dir) {
    if (!this.selectedTrackId || !this.sceneData) return;
    const tr = this.sceneData.tracks.find((t) => t.track_id === this.selectedTrackId);
    if (!tr || !tr.keyframe_frames.length) return;
    const kfs = tr.keyframe_frames;
    if (dir > 0) {
      const nxt = kfs.find((f) => f > this.frameIndex);
      if (nxt !== undefined) this.loadFrame(nxt);
    } else {
      const prev = [...kfs].reverse().find((f) => f < this.frameIndex);
      if (prev !== undefined) this.loadFrame(prev);
    }
  }

  _isEditable() {
    return Boolean(this.sceneData && EDITABLE_STATUSES.has(this.sceneData.scene.status));
  }

  _selectedFrameBox() {
    if (!this.frameData || !this.selectedTrackId) return null;
    return this._frameBoxes().find((b) => b.track_id === this.selectedTrackId) || null;
  }

  _findSegmentForTrackAtFrame(trackId, frameIndex) {
    const segs = this.segmentsData?.segments || [];
    return (
      segs.find((s) => s.track_id === trackId && s.start_frame <= frameIndex && frameIndex <= s.end_frame) ||
      segs.find((s) => s.track_id === trackId) ||
      null
    );
  }

  _selectTrack(trackId) {
    if (trackId === this.selectedTrackId) return true;
    if (!this.allowNavigation()) return false;
    this.selectedTrackId = trackId;
    this.previewDismissed = false;
    this._applyFrameDisplayFilters();
    this._renderTrackList();
    this._renderTimeline();
    this._renderInspector();
    return true;
  }

  _renderSceneChrome() {
    const sc = this.sceneData.scene;
    document.getElementById("studio-scene-name").textContent = sc.name;
    const stCell = document.getElementById("studio-status-cell");
    stCell.textContent = formatStatus(sc.status);
    stCell.dataset.status = sc.status;
    document.getElementById("studio-rev-label").textContent = `rev ${sc.revision}`;

    const editable = this._isEditable();
    const lockedBanner = document.getElementById("locked-banner");
    lockedBanner.hidden = editable;
    if (!editable) {
      document.getElementById("locked-banner-text").textContent =
        ["todo", "pre_labeled"].includes(sc.status) ? "Bấm Nhận cảnh để bắt đầu gán nhãn." : formatStatus(sc.status);
    }

    document.getElementById("btn-undo").disabled = !editable || !this.sceneData.undo_available;
    const discBtn = document.getElementById("btn-discover-intermediate");
    if (discBtn) discBtn.disabled = !editable;
    const batchApplyBtn = document.getElementById("btn-batch-apply");
    if (batchApplyBtn) batchApplyBtn.disabled = !editable;

    for (const id of ["toggle-auto-interp", "toggle-auto-interp-active"]) {
      const elNode = document.getElementById(id);
      if (elNode) elNode.checked = Boolean(sc.auto_interpolate);
    }
    for (const id of ["select-curve-mode", "select-curve-mode-active"]) {
      const elNode = document.getElementById(id);
      if (elNode) elNode.value = sc.curve_mode;
    }

    this._renderWorkflowActions();
    this._renderTrackList();
    this._renderSegmentsPanel();
    this._renderQaPanel();
    this._renderSceneMetrics();
  }

  _renderWorkflowActions() {
    const wrap = document.getElementById("studio-workflow-actions");
    if (!wrap || !this.sceneData) return;
    clearChildren(wrap);
    const sc = this.sceneData.scene;
    const isReviewer = ["reviewer", "admin"].includes(appState.role);

    if (["todo", "pre_labeled"].includes(sc.status)) {
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm btn-primary", onclick: () => this._executeWorkflow("claim") },
          "Nhận cảnh",
        ),
      );
    } else if (sc.status === "in_labeling") {
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm", onclick: () => this._executeWorkflow("unclaim") },
          "Trả cảnh",
        ),
      );
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm btn-primary", onclick: () => { if (confirm("Đã kiểm tra các hộp và đoạn dự đoán? Gửi cảnh cho người duyệt sẽ khóa chỉnh sửa đến khi có yêu cầu sửa.")) this._executeWorkflow("submit_qa"); } },
          "Gửi kiểm tra",
        ),
      );
    } else if (sc.status === "rework") {
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm btn-primary", onclick: () => { if (confirm("Đã kiểm tra các hộp và đoạn dự đoán? Gửi cảnh cho người duyệt sẽ khóa chỉnh sửa đến khi có yêu cầu sửa.")) this._executeWorkflow("submit_qa"); } },
          "Gửi lại",
        ),
      );
    } else if (sc.status === "in_qa" && isReviewer) {
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm btn-danger", onclick: () => this._openReasonModal("request_rework", "Request Rework", "Reason for rework") },
          "Request Rework",
        ),
      );
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm btn-primary", onclick: () => this._executeWorkflow("approve") },
          "Approve Scene",
        ),
      );
    } else if ((sc.status === "approved" || sc.status === "exported") && isReviewer) {
      wrap.appendChild(
        el(
          "button",
          { type: "button", class: "btn btn-sm", onclick: () => this._openReasonModal("reopen", "Reopen Scene", "Reason for reopening") },
          "Reopen",
        ),
      );
    }
  }

  _makeStatusBadges(item) {
    const badges = [];
    const rs = item.review_state;
    if (item.source === "preview") {
      badges.push(el("span", { class: "badge badge-draft" }, "XEM TRƯỚC"));
    } else if (item.needs_categorization || rs === "needs_categorization") {
      badges.push(el("span", { class: "badge badge-needs-class" }, "Chưa phân lớp"));
    } else if (item.source === "keyframe" || rs === "confirmed") {
      badges.push(el("span", { class: "badge badge-anchor" }, "MỐC"));
    } else if (rs === "reviewed_accepted") {
      badges.push(el("span", { class: "badge badge-reviewed" }, "REVIEWED"));
    } else {
      badges.push(el("span", { class: "badge badge-draft" }, "CẦN DUYỆT"));
    }
    if (item.granularity === "detector_coarse") {
      badges.push(el("span", { class: "badge badge-coarse" }, "Lớp sơ bộ"));
    } else if (item.granularity === "custom_unknown") {
      badges.push(el("span", { class: "badge" }, "CUSTOM"));
    }
    if (item.has_sensor_coverage === false) {
      badges.push(el("span", { class: "badge badge-danger" }, "NO SENSOR"));
    }
    if (item.interval_recommendation === "accept_interval") {
      badges.push(el("span", { class: "badge badge-reviewed" }, "REC: ACCEPT"));
    } else if (item.interval_recommendation === "request_keyframe" && item.suggested_review_frame !== null && item.suggested_review_frame !== undefined) {
      badges.push(el("span", { class: "badge badge-coarse" }, `REC: ADD KF F${item.suggested_review_frame}`));
    }
    return badges;
  }

  _renderTrackList() {
    const listEl = document.getElementById("track-list");
    const countEl = document.getElementById("tracks-count");
    if (!listEl || !this.sceneData) return;
    clearChildren(listEl);

    const tracks = this._filteredSceneTracks();
    if (countEl) countEl.textContent = String(this.sceneData.tracks.length);
    this._renderCounters();

    if (tracks.length === 0) {
      listEl.appendChild(el("li", { class: "qa-item muted-text" }, this.sceneData.tracks.length ?
        "Không có vật thể phù hợp." : this.draftBox?.isNew ? "Hộp mới chưa lưu" : "Chọn lớp rồi nhấn N để vẽ."));
      return;
    }

    for (const tr of tracks) {
      const cat = tr.nuscenes_category || tr.class_name;
      const badges = [];
      if (tr.needs_categorization) badges.push(el("span", { class: "badge badge-needs-class" }, "Chưa phân lớp"));
      if (tr.granularity === "detector_coarse") badges.push(el("span", { class: "badge badge-coarse" }, "Lớp sơ bộ"));
      if (tr.review_state === "reviewed_accepted") badges.push(el("span", { class: "badge badge-reviewed" }, "REVIEWED"));
      if (tr.absence_intervals && tr.absence_intervals.length > 0) {
        badges.push(el("span", { class: "badge badge-danger" }, `ABS×${tr.absence_intervals.length}`));
      }

      const item = el(
        "li",
        {
          class: `track-item${tr.track_id === this.selectedTrackId ? " is-selected" : ""}`,
          tabindex: "0",
          title: tr.track_id,
          onclick: async event => {
            if (!this._selectTrack(tr.track_id)) return;
            const now = performance.now();
            const twice = event.detail === 2 || (this.lastRow?.track === tr && now-this.lastRow.time < 450);
            this.lastRow = twice ? null : {track:tr,time:now};
            if (!twice) return;
            if (!this._selectedFrameBox()) await this.loadFrame(tr.first_frame);
            if (this.selectedTrackId === tr.track_id) this._focusSelected();
          },
          onkeydown: (event) => {
            if (["Enter", " "].includes(event.key)) {
              event.preventDefault();
              event.stopPropagation();
              this._selectTrack(tr.track_id);
            }
          },
        },
        el("span", { class: "track-dot", style: `background:${getClassColor(cat)}` }),
        el(
          "div",
          { class: "track-main" },
          el("span", { class: "track-id-text tabular" }, trackName(tr)),
          el(
            "span",
            { class: "muted-text tabular" },
            `F${tr.first_frame}–F${tr.last_frame} · ${tr.keyframe_count} mốc`,
          ),
          badges.length > 0 ? el("div", { class: "badge-row" }, ...badges) : null,
        ),
        tr.open_issues > 0
          ? el("span", { class: "sev-blocker tabular" }, `!${tr.open_issues}`)
          : null,
      );
      listEl.appendChild(item);
    }
  }

  _renderSegmentsPanel() {
    const segs = this.segmentsData?.segments || [];
    const summary = this.segmentsData?.summary || {};
    const reids = this.segmentsData?.reid_candidates || [];
    const intermediates = this.segmentsData?.intermediate_proposals || [];
    const editable = this._isEditable();

    const tabCount = document.getElementById("segments-count");
    if (tabCount) tabCount.textContent = String(summary.unreviewed_segments ?? segs.length);
    const sumLabel = document.getElementById("segments-summary-label");
    if (sumLabel) sumLabel.textContent = `${summary.unreviewed_segments ?? 0} / ${segs.length}`;

    // Re-ID Candidates section
    const reidSection = document.getElementById("reid-section");
    const reidList = document.getElementById("reid-list");
    const reidCount = document.getElementById("reid-count");
    if (reidSection && reidList) {
      reidSection.hidden = reids.length === 0;
      if (reidCount) reidCount.textContent = String(reids.length);
      clearChildren(reidList);
      for (const c of reids) {
        reidList.appendChild(
          el(
            "li",
            {
              class: "qa-item",
              onclick: () => {
                this.selectedTrackId = c.track_id;
                this.loadFrame(c.frame_index);
              },
            },
            el(
              "div",
              { class: "qa-item-head" },
              el("span", { class: "sev-warning" }, `${c.track_id} ↔ ${c.target_track_id}`),
              el("span", { class: "tabular" }, `F${c.frame_index}`),
            ),
            el("span", { class: "muted-text" }, c.reason),
            editable
              ? el(
                  "div",
                  { class: "seg-actions-row" },
                  c.kind === "reentry_fragment"
                    ? el(
                        "button",
                        {
                          type: "button",
                          class: "btn btn-xs btn-primary",
                          onclick: (ev) => {
                            ev.stopPropagation();
                            this._runTrackOp({
                              op: "resolve_reid",
                              track_id: c.track_id,
                              target_track_id: c.target_track_id,
                              action: "merge",
                            });
                          },
                        },
                        "Merge",
                      )
                    : null,
                  el(
                    "button",
                    {
                      type: "button",
                      class: "btn btn-xs",
                      onclick: (ev) => {
                        ev.stopPropagation();
                        this._runTrackOp({
                          op: "resolve_reid",
                          track_id: c.track_id,
                          target_track_id: c.target_track_id,
                          action: "keep_separate",
                        });
                      },
                    },
                    "Keep Separate",
                  ),
                )
              : null,
          ),
        );
      }
    }

    // Intermediate proposals section
    const interSection = document.getElementById("intermediate-section");
    const interList = document.getElementById("intermediate-list");
    const interCount = document.getElementById("intermediate-count");
    if (interSection && interList) {
      interSection.hidden = intermediates.length === 0;
      if (interCount) interCount.textContent = String(intermediates.length);
      clearChildren(interList);
      for (const ip of intermediates) {
        interList.appendChild(
          el(
            "li",
            {
              class: "qa-item",
              onclick: () => {
                this.selectedTrackId = ip.track_id;
                this.loadFrame(ip.first_frame);
              },
            },
            el(
              "div",
              { class: "qa-item-head" },
              el("span", { class: "tabular" }, ip.track_id),
              el("span", { class: "tabular" }, `F${ip.first_frame}–F${ip.last_frame}`),
            ),
            el(
              "span",
              { class: "muted-text" },
              `${ip.nuscenes_category} · ${ip.box_count} frame(s) · ${formatElapsed(ip.elapsed_s)}`,
            ),
          ),
        );
      }
    }

    // Risk-ranked segments list
    const segList = document.getElementById("segment-list");
    if (!segList) return;
    clearChildren(segList);
    if (segs.length === 0) {
      segList.appendChild(el("li", { class: "qa-item muted-text" }, "No track segments yet."));
      return;
    }

    for (const seg of segs) {
      const riskVal = Number(seg.risk_score || 0);
      const sevClass = riskVal >= 0.6 ? "sev-error" : riskVal >= 0.35 ? "sev-warning" : "sev-info";
      const probText =
        seg.est_pass_prob_095 !== null && seg.est_pass_prob_095 !== undefined
          ? `P95 ${(seg.est_pass_prob_095 * 100).toFixed(0)}%`
          : seg.calibration_support || "uncalibrated";
      const jumpFrame = seg.suggested_review_frame ?? seg.start_frame;

      segList.appendChild(
        el(
          "li",
          {
            class: "qa-item",
            onclick: () => {
              this.selectedTrackId = seg.track_id;
              this.loadFrame(jumpFrame);
            },
          },
          el(
            "div",
            { class: "qa-item-head" },
            el("span", { class: "tabular" }, `${seg.track_id} · F${seg.start_frame}–F${seg.end_frame}`),
            el("span", { class: `${sevClass} tabular` }, `risk ${riskVal.toFixed(2)}`),
          ),
          el(
            "div",
            { class: "seg-meta-row tabular" },
            el("span", {}, `${seg.native_category}`),
            el("span", {}, `Δt ${Number(seg.span_s || 0).toFixed(1)}s · ${probText}`),
          ),
          el("div", { class: "badge-row" }, ...this._makeStatusBadges(seg)),
          seg.risk_reasons && seg.risk_reasons.length > 0
            ? el("span", { class: "muted-text" }, seg.risk_reasons.join(", "))
            : null,
          el(
            "div",
            { class: "seg-actions-row" },
            el(
              "button",
              {
                type: "button",
                class: "btn btn-xs",
                onclick: (ev) => {
                  ev.stopPropagation();
                  this.selectedTrackId = seg.track_id;
                  this.loadFrame(jumpFrame);
                },
              },
              `Review F${jumpFrame}`,
            ),
            editable && seg.needs_review && !seg.needs_categorization
              ? el(
                  "button",
                  {
                    type: "button",
                    class: "btn btn-xs btn-ok",
                    onclick: (ev) => {
                      ev.stopPropagation();
                      this._runTrackOp({
                        op: "accept_segment",
                        track_id: seg.track_id,
                        start_frame: seg.start_frame,
                        end_frame: seg.end_frame,
                      });
                    },
                  },
                  "Accept",
                )
              : null,
          ),
        ),
      );
    }
  }

  async _runBatchReview(preview) {
    if (!this.sceneData) return;
    const clsVal = document.getElementById("batch-filter-class")?.value || "all";
    const maxRiskRaw = Number(document.getElementById("batch-filter-max-risk")?.value);
    const payload = {
      preview: Boolean(preview),
      action: "approve",
      max_risk_score: Number.isFinite(maxRiskRaw) ? maxRiskRaw : 1.0,
    };
    if (clsVal !== "all") {
      payload.class_names = [clsVal];
    }
    if (!preview) {
      payload.base_revision = this.sceneData.scene.revision;
    }
    try {
      const res = await api.batchReviewSegments(this.sceneToken, payload);
      const boxEl = document.getElementById("batch-preview-box");
      if (preview) {
        if (boxEl) {
          boxEl.hidden = false;
          clearChildren(boxEl);
          boxEl.appendChild(
            el("strong", {}, `Preview: ${res.affected_box_count} draft box(es) in ${res.affected_track_ids.length} track(s)`),
          );
          boxEl.appendChild(
            el("span", {}, `Matched segments: ${res.matched_segment_ids.length} · Preserved anchors: ${res.preserved_keyframe_count}`),
          );
          if (res.affected_track_ids.length > 0) {
            boxEl.appendChild(
              el("span", { class: "muted-text" }, `Vật thể: ${res.affected_track_ids.slice(0, 8).join(", ")}${res.affected_track_ids.length > 8 ? "…" : ""}`),
            );
          }
          if (res.skipped_needs_categorization_count > 0) {
            boxEl.appendChild(
              el("span", { class: "sev-warning" }, `Skipped ${res.skipped_needs_categorization_count} box(es) needing class.`),
            );
          }
        }
      } else {
        if (boxEl) boxEl.hidden = true;
        showToast(
          `Batch approved ${res.affected_box_count} draft box(es) across ${res.affected_track_ids.length} track(s).`,
          "ok",
        );
        await this.reloadAll();
      }
    } catch (err) {
      this._handleApiError(err);
    }
  }

  _renderQaPanel() {
    const issues = this.sceneData?.issues || [];
    const warnings = this.qcData?.warnings || [];
    const openIssues = issues.filter((i) => i.status === "open");
    document.getElementById("qa-count").textContent = String(openIssues.length + warnings.length);
    document.getElementById("qa-issues-count").textContent = `${openIssues.length} open`;
    document.getElementById("qc-warnings-count").textContent = String(warnings.length);

    const issueList = document.getElementById("qa-issue-list");
    clearChildren(issueList);
    if (issues.length === 0) {
      issueList.appendChild(el("li", { class: "qa-item muted-text" }, "No QA issues logged."));
    } else {
      for (const iss of issues) {
        const btns = el(
          "div",
          { class: "prop-row" },
          iss.status === "open"
            ? el(
                "button",
                {
                  type: "button",
                  class: "btn btn-xs",
                  onclick: (ev) => {
                    ev.stopPropagation();
                    this._updateIssueStatus(iss.issue_id, "resolved");
                  },
                },
                "Resolve",
              )
            : el(
                "button",
                {
                  type: "button",
                  class: "btn btn-xs",
                  onclick: (ev) => {
                    ev.stopPropagation();
                    this._updateIssueStatus(iss.issue_id, "open");
                  },
                },
                "Reopen",
              ),
          iss.status === "open"
            ? el(
                "button",
                {
                  type: "button",
                  class: "btn btn-xs",
                  onclick: (ev) => {
                    ev.stopPropagation();
                    this._updateIssueStatus(iss.issue_id, "wontfix");
                  },
                },
                "Wontfix",
              )
            : el("span", { class: "muted-text" }, iss.status),
        );
        issueList.appendChild(
          el(
            "li",
            {
              class: "qa-item",
              onclick: () => {
                if (!this.allowNavigation()) return;
                if (iss.track_id) this.selectedTrackId = iss.track_id;
                this.loadFrame(iss.frame_index);
              },
            },
            el(
              "div",
              { class: "qa-item-head" },
              el("span", { class: `sev-${iss.severity}` }, `${iss.severity} · ${iss.issue_type}`),
              el("span", { class: "tabular" }, `F${iss.frame_index}`),
            ),
            el("span", {}, iss.comment),
            iss.track_id ? el("span", { class: "muted-text tabular" }, `Track: ${iss.track_id}`) : null,
            btns,
          ),
        );
      }
    }

    const groups = this.qcData?.review_units || [];
    document.getElementById("research-review-units").hidden = !groups.length;
    document.getElementById("research-review-list").replaceChildren(...groups.map(unit =>
      el("li", {class:"qa-item"}, el("button",{
        type:"button", class:"btn btn-xs", onclick:()=>{
          if (!this.allowNavigation()) return;
          if (unit.track_id) this.selectedTrackId = unit.track_id;
          this.loadFrame(unit.representative_frame_index);
        },
      }, `F${unit.start_frame_index}–F${unit.end_frame_index} · ${unit.warning_count} lỗi · ${unit.track_id || "Cảnh"}`))));
    const warnList = document.getElementById("qc-warning-list");
    clearChildren(warnList);
    if (warnings.length === 0) {
      warnList.appendChild(el("li", { class: "qa-item muted-text" }, "All label-free Auto-QC checks clear."));
    } else {
      for (const w of warnings) {
        warnList.appendChild(
          el(
            "li",
            {
              class: "qa-item",
              onclick: () => {
                if (!this.allowNavigation()) return;
                if (w.track_id) this.selectedTrackId = w.track_id;
                this.loadFrame(w.frame_index);
              },
            },
            el(
              "div",
              { class: "qa-item-head" },
              el("span", { class: `sev-${w.severity}` }, `${w.severity} · ${w.code}`),
              el("span", { class: "tabular" }, `F${w.frame_index}`),
            ),
            el("span", {}, w.message),
            w.track_id ? el("span", {class: "muted-text"}, `Track ${w.track_id} · QC tự động`) : null,
          ),
        );
      }
    }
  }

  _renderSceneMetrics() {
    const elNode = document.getElementById("inspector-scene-metrics");
    if (!elNode || !this.sceneData) return;
    clearChildren(elNode);
    const m = this.sceneData.metrics;
    const rs = this.sceneData.review_summary || {};
    const rows = [
      `Boxes: ${m.total_boxes} (${rs.confirmed || 0} anchor, ${rs.reviewed_accepted || 0} reviewed, ${rs.unreviewed_draft || 0} draft)`,
      `Vật thể: ${m.track_count} · Needs class: ${rs.needs_categorization || 0} · Issues: ${m.open_issues}`,
      `Duration: ${formatElapsed(this.sceneData.elapsed_s)} · Missing sensors: ${(this.sceneData.missing_sensor_frames || []).length}`,
      `Active work: ${formatDuration(m.active_s)} (Labeler ${formatDuration(m.labeler_active_s)} / QA ${formatDuration(m.reviewer_active_s)})`,
    ];
    for (const line of rows) {
      elNode.appendChild(el("div", {}, line));
    }
  }

  _renderPrelabelButtons() {
    const editable = this._isEditable();
    const frameHasPre = Boolean(this.frameData?.boxes?.some((b) => b.source === "prelabel"));
    const sceneHasPre = (this.sceneData?.metrics?.prelabel_count || 0) > 0;
    const btnF = document.getElementById("btn-accept-frame-prelabels");
    const btnS = document.getElementById("btn-accept-scene-prelabels");
    if (btnF) btnF.hidden = !(editable && frameHasPre);
    if (btnS) btnS.hidden = !(editable && sceneHasPre);
  }

  _renderTimeline() {
    if (!this.sceneData || !this.frameData) return;
    const strip = document.getElementById("timeline-strip");
    clearChildren(strip);

    document.getElementById("timeline-frame-label").textContent =
      `F${this.frameIndex} / ${this.sceneData.scene.frame_count - 1}`;
    const elLabel = document.getElementById("timeline-elapsed-label");
    if (elLabel) {
      elLabel.textContent = `${formatElapsed(this.frameData.elapsed_s)} / ${formatElapsed(this.sceneData.elapsed_s)}`;
    }
    this._renderCounters();

    const sensorWarn = document.getElementById("timeline-sensor-warn");
    if (sensorWarn) {
      sensorWarn.hidden = this.frameData.sensor_available !== false;
    }

    // Build selected-track timeline markers (anchors, reviewed, drafts, absences, suggested review frames)
    const trajMap = new Map();
    const absentFrames = new Set();
    const suggestedFrames = new Set();
    const trackMetaPill = document.getElementById("timeline-track-meta");
    const selectedPreview = this._selectedFrameBox()?.source === "preview";

    if (trackMetaPill) trackMetaPill.hidden = true;
    if (this.selectedTrackId) {
      const pts = this.frameData.trajectories?.[this.selectedTrackId] || [];
      for (const p of pts) {
        trajMap.set(p.frame_index, p);
      }
      for (const ab of this.sceneData.absence_intervals || []) {
        if (ab.track_id === this.selectedTrackId) {
          for (let f = ab.start_frame; f <= ab.end_frame; f += 1) {
            absentFrames.add(f);
          }
        }
      }
      for (const seg of this.segmentsData?.segments || []) {
        const frame = seg.suggested_review_frame;
        const box = trajMap.get(frame);
        if (!this.draftDirty && seg.track_id === this.selectedTrackId && Number.isInteger(frame) &&
            box && box.source !== "keyframe" && box.review_state !== "reviewed_accepted" && !absentFrames.has(frame)) {
          suggestedFrames.add(frame);
        }
      }
      const tr = this.sceneData.tracks.find((t) => t.track_id === this.selectedTrackId);
      if (trackMetaPill && tr) {
        trackMetaPill.textContent = `${trackName(tr)} · ${tr.keyframe_count} mốc`;
        trackMetaPill.hidden = false;
      }
    } else if (trackMetaPill) {
      trackMetaPill.hidden = true;
    }

    for (const fr of this.sceneData.frames) {
      const markers = el("div", { class: "frame-markers" });
      const pt = trajMap.get(fr.frame_index);
      const isAbsent = absentFrames.has(fr.frame_index);
      const isSuggested = suggestedFrames.has(fr.frame_index);
      const noSensor = fr.sensor_available === false;
      const isPreview = fr.frame_index === this.frameIndex && selectedPreview;

      const mark = (symbol, kind, text) => markers.appendChild(el("span", {
        class: `frame-glyph frame-${kind}`, title: text, "aria-hidden": "true",
      }, symbol));
      const sources = {
        keyframe: ["●", "keyframe", "Mốc đã xác nhận"],
        interpolated: ["▪", "interpolated", "Nội suy"],
        propagated: ["▫", "propagated", "Ngoại suy"],
        prelabel: ["▸", "prelabel", "Nhãn gợi ý"],
      };
      if (pt?.source === "keyframe" && pt.research_seed) mark("◆","reference-anchor","Mốc tham chiếu");
      else if (pt && sources[pt.source]) mark(...sources[pt.source]);
      if (isPreview) mark("◇", "preview", "Preview tạm · chưa lưu");
      if (pt?.review_state === "reviewed_accepted") mark("✓", "reviewed", "Đã duyệt");
      if (isAbsent) mark("×", "outside", "Vắng");
      if (isSuggested) mark("?", "review", "Có đề xuất kiểm tra");
      if (fr.open_issues > 0) mark("!", "issue", "Có lỗi QC");

      const clsList = ["frame-cell"];
      if (fr.frame_index === this.frameIndex) clsList.push("is-active");
      if (isAbsent) clsList.push("is-absent");
      if (isSuggested) clsList.push("is-suggested-review");
      if (noSensor) clsList.push("is-no-sensor");

      const titleParts = [`F${fr.frame_index} (${formatElapsed(fr.elapsed_s)})`];
      if (pt && sources[pt.source]) titleParts.push(sources[pt.source][2]);
      if (isPreview) titleParts.push("Preview tạm · chưa lưu");
      if (this.selectedTrackId && !pt && !isPreview && !isAbsent) titleParts.push("Chưa gán nhãn");
      if (isAbsent) titleParts.push("Vắng");
      if (isSuggested) titleParts.push("Có đề xuất kiểm tra");
      if (noSensor) titleParts.push("Missing LiDAR sensor file");

      const cell = el(
        "button",
        {
          type: "button",
          class: clsList.join(" "),
          title: titleParts.join(" · "),
          onclick: () => this.loadFrame(fr.frame_index),
        },
        el("span", {}, fr.frame_index),
        markers,
      );
      strip.appendChild(cell);
    }
  }

  _renderGuidance() {
    const box = this._selectedFrameBox();
    if (box) document.getElementById("insp-track-id").style.borderLeft = "6px solid "+getClassColor(box.nuscenes_category || box.class_name);
    renderCamera(this, box);
    renderSections(this, box);
    let message = "Chọn một vật thể hoặc dùng Vẽ hộp để đặt mốc đầu tiên.";
    if (box && !this.supportCount) {
      message = "Chưa đủ dữ liệu LiDAR. Kiểm tra ảnh và khung lân cận trước khi đặt mốc.";
    } else if (box?.source === "preview") {
      message = box.method_used === "sample_scan_match"
        ? "Hộp nháp bám theo cụm điểm LiDAR. Kiểm tra vị trí rồi nhấn K để lưu."
        : "Hộp nháp giữ vị trí trong tọa độ global. Chỉnh theo cụm điểm rồi nhấn K.";
    } else if (box?.source === "keyframe") {
      message = "Đã lưu mốc. Chọn khung tiếp theo trên thanh dưới hoặc lấy đề xuất kiểm tra.";
    } else if (box) {
      message = "Đối chiếu hộp nháp với ảnh và LiDAR. Chỉnh thử rồi bấm Đặt mốc để lưu.";
    }
    if (["todo","pre_labeled"].includes(this.sceneData.scene.status)) message = "Bấm Nhận cảnh để bắt đầu chỉnh nhãn.";
    else if (!this._isEditable()) message = "Cảnh đang ở chế độ xem. Kiểm tra từng vật thể trước khi duyệt.";
    const guide = document.getElementById("next-action");
    const absence=this._frameTrackAbsence();
    const quick=document.getElementById("track-quick");
    quick.hidden=!this.selectedTrackId || !this._isEditable();
    
    document.getElementById("btn-track-occluded").hidden=!box;
    document.getElementById("btn-track-occluded").setAttribute("aria-pressed",String(["partial","heavy"].includes(box?.visibility)));
    document.getElementById("btn-track-outside").textContent=absence?.reason==="outside"?"Xuất hiện lại (O)":"Ngoài cảnh (O)";
    document.getElementById("btn-restore-box").hidden=absence?.reason!=="deleted_box";
    for (const id of ["btn-fit-points","btn-fit-ground"]) document.getElementById(id).hidden=!box;
    if (!box && this.selectedTrackId) message=absence?.reason==="outside"
      ? "Ngoài cảnh ở khung này. Khi thấy vật thể, bấm Xuất hiện lại, chỉnh hộp rồi nhấn K."
      : absence?.reason==="exited_scene" ? "Track đã kết thúc trước khung này."
      : absence?.reason==="deleted_box" ? "Đã xóa riêng hộp của khung này." : "K mở nháp từ mốc gần nhất. Chỉnh đúng vật thể rồi nhấn K lần nữa để lưu.";

    guide.textContent = this.draftDirty ? "Đang chỉnh thử. Bấm Đặt mốc để lưu hoặc Hoàn nguyên." : message;
    const tail = this.frameData?.tail_status?.[this.selectedTrackId];
    const tailInfo = document.getElementById("tail-status");
    tailInfo.hidden = !tail;
    if (tail) {
      const reason = TAIL_REASONS[tail.reason];
      tailInfo.textContent = tail.frames.length
        ? `Dự đoán ${compactFrameRanges(tail.frames)} · dừng ở ${reason}`
        : reason;
      if (tail.reviewed_frames?.length) {
        tailInfo.textContent += ` · Đã duyệt ${compactFrameRanges(tail.reviewed_frames)}`;
      }
      if (!this.sceneData.scene.auto_interpolate) {
        tailInfo.textContent += " · Tự nội suy tắt. Bấm Nội suy lại khi có đủ mốc.";
      }
    }
    if (!this.draftDirty && this._isEditable() && box?.source === "keyframe" && (this.sceneToken.startsWith("v7-") || this.frameIndex + 1 < this.sceneData.scene.frame_count)) {
      if(this.sceneToken.startsWith("v7-")){
        guide.append(" ",el("button",{type:"button",id:"pilot-next",onclick:()=>this._guideNext(box,false)},"Mốc tiếp theo")," ",el("button",{type:"button",id:"pilot-back",onclick:()=>this._guideNext(box,true)},"Kiểm ngược V5")," ",el("button",{type:"button",id:"pilot-predict",onclick:()=>this._guideNext(box,false,"forecast")},"Dự báo V6")," ",el("button",{type:"button",id:"pilot-track",onclick:()=>this._guideNext(box,false,"track")},"Bám +1 V6")," ",el("button",{type:"button",id:"pilot-review",onclick:()=>this._guideNext(box,false,"review")},"Rà đoạn V7")," ",el("span",{id:"pilot-result"}));
      }
      guide.append(" ", el("button", {
        type:"button", onclick:()=>this._suggestReview(box),
      }, "Đề xuất khung kiểm tra"));
    }
  }

  async _pilot(op,args={}) {
    const response=await fetch('/api/pilot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scene:this.sceneToken,frame:this.frameIndex,op,...args})});
    if(!response.ok)throw Error('Không thể xử lý yêu cầu thử nghiệm');
    return response.json();
  }
  _event(event){
    return this._pilot('event',{event}).catch(()=>{document.getElementById('pilot-state').textContent='Lỗi ghi phiên';return null});
  }
  async _guideNext(box,reverse,mode="next") {
    const scene=this.sceneToken,i=this.frameIndex,tid=box.track_id,rev=this.sceneData.scene.revision;
    const guide=document.getElementById('pilot-result');
    const serial=this._guideSerial=(this._guideSerial||0)+1;
    const valid=()=>this._guideSerial===serial&&this.sceneToken===scene&&this.selectedTrackId===tid&&this.sceneData?.scene.revision===rev&&!this.draftDirty;
    this.stopPlay();
    guide.textContent='Đang kiểm các scan LiDAR…';
    try {
      this._event('guide');
      const a=await this._pilot(mode,{track:tid,reverse});
      if (!valid()||this.frameIndex!==i)return;
      guide.textContent=(reverse?'Kiểm ngược · ':'')+a.reason+' ';
      if(mode==="review"){
        if(a.r<i)guide.append(el("button",{type:"button",onclick:()=>{if(valid()&&this.frameIndex===i)this.loadFrame(a.r)}},"Xem F"+a.r));
        return;
      }
      if(mode==="forecast")return;
      if(a.r<=i){guide.append('Giữ mốc, kiểm tra thủ công.');return}
      const button=el('button',{type:'button',id:'pilot-jump',onclick:async()=>{
        if(!valid()||this.frameIndex!==i)return;
        await this.loadFrame(a.r);
        if(!valid()||this.frameIndex!==a.r||this.frameData?.frame?.frame_index!==a.r||this._frameTrackAbsence()||!a.hint||this.frameData.boxes.some(b=>b.track_id===tid))return;
        this.draftBox={...box,...a.hint,frame_index:a.r,source:'preview',method_used:'v7',source_anchors:[i],visibility:'full',isNew:false};
        this.draftDirty=true;this._applyFrameDisplayFilters();this._renderInspector();this._renderTimeline();
        document.getElementById('next-action').textContent='Nháp LiDAR · Kiểm ID, hướng, đáy và mức che trước khi nhấn K. Hoàn nguyên để bỏ.';
        this._event('open');
      }},(a.r===i+1?'Kiểm ':'Thử mốc ')+'F'+a.r+' (+'+(a.r-i)+' · '+a.elapsed.toFixed(2)+' s)');
      guide.append(button);
    }catch(e){if(valid()&&this.frameIndex===i)guide.textContent=e.message}
  }
  async _safeFit(box) {
    const scene=this.sceneToken,i=this.frameIndex,info=document.getElementById('fit-info');
    this._event('fit');
    const stamp=()=>JSON.stringify([this.sceneToken,this.frameIndex,this._selectedFrameBox(),this.draftDirty]);
    const beforeStamp=stamp();
    try{
      const a=await this._pilot('fit',{cat:box.nuscenes_category,geometry:{center_xyz:box.center_lidar_xyz,size_wlh:box.size_wlh,rotation_wxyz:box.rotation_lidar_wxyz}});
      if(stamp()!==beforeStamp||this.savingBox)return;
      if(!a.center_lidar_xyz){info.textContent=a.reason;return}
      const before={box,draft:this.draftBox,dirty:this.draftDirty};
      this.draftBox={...box,...a};this.draftDirty=true;this._applyFrameDisplayFilters();this._populateInspectorFields(this.draftBox);this._renderDraftStatus();
      this.fitCompare={before,after:this.draftBox,showBefore:false};
      const compare=document.getElementById('btn-compare-fit');
      compare.hidden=false;compare.textContent='Xem trước khi fit';
      info.textContent='Nháp · Dịch '+a.shift.toFixed(2)+' m · Kiểm tra rồi bấm K';
    }catch(e){if(scene===this.sceneToken&&this.frameIndex===i)info.textContent=e.message}
  }

  async _suggestReview(box) {
    const scene = this.sceneToken;
    const frame = this.frameIndex;
    try {
      const response = await fetch(`/api/scenes/${encodeURIComponent(scene)}/suggest-review/${encodeURIComponent(box.track_id)}?frame=${frame}`);
      const answer = await response.json();
      if (this.sceneToken !== scene || this.frameIndex !== frame || this.selectedTrackId !== box.track_id || this.draftDirty) return;
      const guide = document.getElementById("next-action");
      if (answer.status !== "inspection_only") {
        guide.textContent = "Chưa đủ bằng chứng. Cần hai mốc người xác nhận và dữ liệu LiDAR hỗ trợ để gợi ý.";
        return;
      }
      guide.replaceChildren("Đề xuất kiểm tra, chưa xác nhận nhãn. ", el("button",{
        type:"button", onclick:()=>this.loadFrame(answer.frame_index),
      },`Mở F${answer.frame_index} (+${answer.elapsed_s.toFixed(2)} s)`));
    } catch (err) {
      this._handleApiError(err);
    }
  }

  _renderInspector() {
    const emptyEl = document.getElementById("inspector-empty");
    const activeEl = document.getElementById("inspector-active");
    const box = this._selectedFrameBox();
    const focusBtn = document.getElementById("btn-focus-box");
    if (focusBtn) focusBtn.disabled = !box;
    document.getElementById("lidar-focus").disabled = !box;
    const anchor = this._nearestAnchor();
    const canStart = !box && anchor && this._isEditable() && !this._frameTrackAbsence();
    document.getElementById("workspace-keyframe-actions").hidden = !box && !canStart;
    document.getElementById("btn-next-anchor").hidden = !canStart;
    document.getElementById("btn-confirm-keyframe").hidden = !box;
    document.getElementById("anchor-context").textContent = canStart
      ? "F"+anchor.frame_index+" → F"+this.frameIndex : box ? trackName(box)+" · F"+this.frameIndex : "";
    document.getElementById("manual-tail").hidden = !box || box.source==="preview" || this.draftDirty;
    const anchors = this.frameData?.trajectories?.[this.selectedTrackId]?.filter(p=>p.source==="keyframe") || [];
    document.getElementById("btn-op-interp").hidden = anchors.length<2 || this.draftDirty || !this._isEditable();
    document.getElementById("enable-short-tail").parentElement.hidden = !box;
    document.getElementById("btn-end-track-here").hidden =
      !box || !this._isEditable() || this.frameIndex >= this.sceneData.scene.frame_count - 1;

    if (!box) {
      this._renderDraftStatus();
      emptyEl.hidden = false;
      activeEl.hidden = true;
      return;
    }
    emptyEl.hidden = true;
    activeEl.hidden = false;

    document.getElementById("insp-track-id").textContent = trackName(box);
    document.getElementById("insp-track-id").title = box.isNew ? "" : box.track_id;
    document.getElementById("track-more").hidden = !!box.isNew;
    document.getElementById("insp-source-tag").textContent =
      box.source === "prelabel" && box.score != null ? "Gợi ý " + box.score.toFixed(2) :
      box.source === "keyframe" ? (box.attributes?.research_seed ? "Mốc tham chiếu" : "Mốc đã lưu") :
      ({interpolated:"Nội suy", propagated:"Dự đoán", preview:"Xem trước"})[box.source] || "";

    const badgeWrap = document.getElementById("insp-badges");
    if (badgeWrap) {
      clearChildren(badgeWrap);
      for (const b of this._makeStatusBadges(box)) {
        badgeWrap.appendChild(b);
      }
    }

    // Provenance metadata readout
    const provEl = document.getElementById("insp-provenance-meta");
    if (provEl) {
      clearChildren(provEl);
      const prov = box.provenance || {};
      if (box.method_used) provEl.append(el("div", {}, `Phương pháp · ${box.method_used}`));
      if (prov.fallback_reason) provEl.append(el("div", {}, `Phương án dự phòng · ${prov.fallback_reason}`));
      if (box.detector_track_id) {
        provEl.appendChild(el("div", {}, `Detector track: ${box.detector_track_id}`));
      }
      if (box.source_anchors && box.source_anchors.length > 0) {
        provEl.appendChild(el("div", {}, `Mốc nguồn · ${box.source_anchors.map((a) => `F${a}`).join(", ")}`));
      }
    }

    this._populateInspectorFields(box);
    this._renderDraftStatus();
    const editable = this._isEditable();
    activeEl.querySelectorAll("input, select, button").forEach((ctrl) => {
      if (ctrl.id === "toggle-auto-interp-active" || ctrl.id === "select-curve-mode-active") return;
      ctrl.disabled = !editable;
    });
    const preview = box.source === "preview";
    for (const id of ["btn-delete-box", "btn-op-reject-box", "btn-prop-fwd", "btn-prop-back"]) {
      document.getElementById(id).hidden = preview;
    }
  }

  _populateInspectorFields(box) {
    const sel = document.getElementById("insp-class");
    const customWrap = document.getElementById("insp-custom-class-wrap");
    const customInput = document.getElementById("insp-custom-class-input");
    const targetCat = box.nuscenes_category || box.class_name;
    if (sel) {
      if ([...sel.options].some((o) => o.value === targetCat)) {
        sel.value = targetCat;
        if (customWrap) customWrap.hidden = true;
      } else {
        sel.value = CUSTOM_OPTION_VALUE;
        if (customWrap) customWrap.hidden = false;
        if (customInput) customInput.value = targetCat;
      }
    }
    const visSel = document.getElementById("insp-visibility");
    const visVal = box.visibility || "full";
    if (visSel) visSel.value = visVal;
    const visWarn = document.getElementById("insp-visibility-warn");
    if (visWarn) visWarn.hidden = visVal !== "unknown";

    const format = (value, digits) => String(Number(value.toFixed(Math.max(digits, 6))));
    document.getElementById("insp-x").value = format(box.center_lidar_xyz[0], 3);
    document.getElementById("insp-y").value = format(box.center_lidar_xyz[1], 3);
    document.getElementById("insp-z").value = format(box.center_lidar_xyz[2], 3);
    document.getElementById("insp-w").value = format(box.size_wlh[0], 3);
    document.getElementById("insp-l").value = format(box.size_wlh[1], 3);
    document.getElementById("insp-h").value = format(box.size_wlh[2], 3);
    document.getElementById("insp-yaw").value = format(box.yaw_lidar_deg, 2);
  }

  _renderDraftStatus() {
    const status = document.getElementById("workspace-save-state");
    const box = this._selectedFrameBox();
    const isPreview = box?.source === "preview";
    const hold = isPreview && box.method_used === "hold";
    status.textContent = this.savingBox ? "Đang lưu…" : this.draftDirty ? "Chỉnh thử · chưa lưu" :
      hold ? `Giữ vị trí từ F${box.source_anchors[0]} · chưa lưu` : isPreview ? "Nháp · chưa lưu" : "Đã đồng bộ";
    status.dataset.dirty = String(this.draftDirty);
    document.getElementById("btn-cancel-draft").hidden = (!this.draftDirty && !isPreview) || this.savingBox;
    document.getElementById("btn-undo").disabled=!this._isEditable() || !(this.draftDirty || this.sceneData?.undo_available);
    document.getElementById("toggle-auto-interp-active").disabled = this.draftDirty || this.savingBox || !this._isEditable();
    document.getElementById("btn-confirm-keyframe").disabled = this.savingBox || !this._isEditable();
  }

  _clearDraft() {
    this.fitCompare=null;
    document.getElementById("btn-compare-fit").hidden=true;
    document.getElementById("fit-info").textContent="";

    if (this.draftBox?.isNew && this.selectedTrackId === this.draftBox.track_id) this.selectedTrackId = null;
    this.draftBox = null;
    this.draftDirty = false;
  }

  cancelDraft() {
    if (this.savingBox) return;
    if (this._selectedFrameBox()?.source === "preview") this.previewDismissed = true;
    this._clearDraft();
    this._applyFrameDisplayFilters();
    this._renderTrackList();
    this._renderTimeline();
    this._renderInspector();
    this._renderDraftStatus();
  }

  allowNavigation() {
    if (this.savingBox) return false;
    if (!this.draftDirty) return true;
    if (!window.confirm("Bỏ thay đổi thử chưa lưu?")) return false;
    this.cancelDraft();
    return true;
  }

  _readDraftFields() {
    const box = this._selectedFrameBox();
    if (!box || !this._isEditable() || this.savingBox) return;
    this.stopPlay();
    this.draftDirty = true;
    const payload = this._inspectorBoxPayload(box, false);
    if (payload) this.draftBox = {
      ...box, center_lidar_xyz: payload.center_xyz, size_wlh: payload.size_wlh,
      yaw_lidar_deg: document.getElementById("insp-yaw").valueAsNumber,
      rotation_lidar_wxyz: payload.rotation_wxyz,
      nuscenes_category: payload.nuscenes_category, visibility: payload.visibility,
    };
    this._applyFrameDisplayFilters();
    if (this.draftBox) document.getElementById("insp-track-id").textContent = trackName(this.draftBox);
    this._renderDraftStatus();
  }

  _showLiveSection(box) {
    const original=this._selectedFrameBox();
    if (!original || original.track_id!==box.track_id || this.frameIndex!==box.frame_index) return;
    const draft={...box,rotation_lidar_wxyz:lidarRotationAtYaw(original,box.yaw_lidar_deg)};
    this.viewer3d?.setBoxes(this._filteredFrameBoxes().map(b=>b.track_id===box.track_id?draft:b),box.track_id);
    // Use the cached image overlays while dragging, without creating a second persisted draft.
    renderCamera(this,draft);
  }

  _restoreLiveSection(box) {
    if (this._selectedFrameBox()!==box) return;
    this.viewer3d?.setBoxes(this._filteredFrameBoxes(),box.track_id);
    renderCamera(this,box);
  }

  _editDraftGeometry(box) {
    const original = this._selectedFrameBox();
    if (this.savingBox || box.frame_index !== this.frameIndex || box.track_id !== original?.track_id) return;
    this.stopPlay();
    this.draftDirty = true;
    this.draftBox = {
      ...box, center_lidar_xyz: [...box.center_lidar_xyz], size_wlh: [...box.size_wlh],
      rotation_lidar_wxyz: lidarRotationAtYaw(original, box.yaw_lidar_deg),
    };
    this._applyFrameDisplayFilters();
    this._populateInspectorFields(this.draftBox);
    this._renderDraftStatus();
  }

  async _confirmKeyframe() {
    const box = this._selectedFrameBox();
    if (!box || box.frame_index !== this.frameIndex || !this._isEditable() || this.savingBox) return;
    if (!this.supportCount) {document.getElementById("next-action").textContent="Thiếu điểm LiDAR. Không lưu.";return;}
    if (box.source === "preview" || this.draftDirty) {
      const payload = this._inspectorBoxPayload(box);
      if (payload) await this._commitBoxPayload({
        ...payload, center_xyz: box.center_lidar_xyz, size_wlh: box.size_wlh, rotation_wxyz: box.rotation_lidar_wxyz,
        anchor_origin: box.isNew ? "draw" : box.method_used === "hold" ? "hold" :
          box.source === "preview" ? "preview" : "edit",
      });
    } else {
      this.stopPlay();
      this.savingBox = true;
      this._renderDraftStatus();
      const sceneToken = this.sceneToken;
      const payload = {
        op: "confirm_keyframe", track_id: box.track_id, frame_index: this.frameIndex,
        auto_extrapolate: document.getElementById("enable-short-tail").checked,
      };
      try {
        if (box.source !== "keyframe") {
          const revision = this.sceneData.scene.revision;
          const plan = await api.applyTrackOp(sceneToken, {...payload, base_revision: revision, preview: true});
          if (sceneToken !== this.sceneToken || this.frameIndex !== box.frame_index ||
              this.sceneData.scene.revision !== revision) return;
          const updated = compactFrameRanges(plan.updated_frames.map(frame => frame.frame_index));
          const removed = compactFrameRanges(plan.removed_frames);
          const maxShift = Math.max(0, ...plan.updated_frames.filter(frame => frame.before_center_xyz).map(
            frame => Math.hypot(...frame.after_center_xyz.map((x, i) => x - frame.before_center_xyz[i])),
          ));
          const detail = [
            updated ? `Tính lại ${updated}. Độ dịch tâm lớn nhất ${maxShift.toFixed(2)} m.` : "",
            removed ? `Thu hồi hộp nháp ở ${removed}.` : "",
          ].filter(Boolean).join("\n");
          if (!window.confirm(`Dùng hộp đang xem làm mốc?\n${detail || "Không có hộp khác cần cập nhật."}`)) return;
        }
        await this._runTrackOp(payload);
      } catch (err) {
        this._handleApiError(err);
      } finally {
        this.savingBox = false;
        this._renderDraftStatus();
      }
    }
  }

  _inspectorBoxPayload(box, report = true) {
    let chosenCat = document.getElementById("insp-class").value;
    if (chosenCat === CUSTOM_OPTION_VALUE) {
      chosenCat = (document.getElementById("insp-custom-class-input")?.value || "").trim();
      if (!chosenCat) {
        if (report) showToast("Nhập tên lớp vật thể.", "error");
        return null;
      }
    }
    const visibility = document.getElementById("insp-visibility")?.value || "full";
    const [x, y, z, w, l, h, yaw] = ["x", "y", "z", "w", "l", "h", "yaw"]
      .map((field) => document.getElementById(`insp-${field}`).valueAsNumber);
    if (![x, y, z, w, l, h, yaw].every(Number.isFinite) || [w, l, h].some(v => v < 0.05 || v > 40)) {
      if (report) showToast("Nhập tọa độ và góc hợp lệ. Kích thước phải từ 0,05 đến 40 m.", "error");
      return null;
    }
    return {
      base_revision: this.sceneData.scene.revision,
      frame_index: this.frameIndex,
      reappear: Boolean(box.reappear),
      track_id: box.isNew ? null : box.track_id,
      nuscenes_category: chosenCat,
      frame: "lidar",
      center_xyz: [x, y, z],
      size_wlh: [w, l, h],
      rotation_wxyz: lidarRotationAtYaw(box, yaw),
      visibility,
    };
  }

  _createDrawnBox(geometry, category) {
    if (!this.frameData || !category || !this._isEditable() || !this.allowNavigation()) return;
    this.setTool("select");
    if (this.classFilter !== "all" && this.classFilter !== category) {
      this.classFilter = "all";
      document.getElementById("class-filter-select").value = "all";
    }
    this.selectedTrackId = "draft-" + (crypto.randomUUID?.() || Date.now());
    this.draftDirty = true;
    this.draftBox = {
      ...geometry, isNew: true, frame_index: this.frameIndex, track_id: this.selectedTrackId,
      source: "preview", nuscenes_category: category, visibility: "full",
    };
    this._applyFrameDisplayFilters();
    this._switchLeftTab("tracks");
    this._renderInspector();
    this._renderTrackList();
    this._renderTimeline();
  }

  async _commitBoxPayload(payload) {
    if (this.savingBox) return null;
    const sceneToken = this.sceneToken;
    this.stopPlay();
    this.savingBox = true;
    this._renderDraftStatus();
    try {
      const res = await api.upsertBox(sceneToken, { ...payload, auto_extrapolate: document.getElementById("enable-short-tail").checked });
      if (this.sceneToken !== sceneToken) return res;
      this._event(this.frameData?.boxes?.some(b=>b.track_id===res.box.track_id&&b.source==='keyframe')?'edit':'save');
      this.selectedTrackId = res.box.track_id;
      this._clearDraft();
      await this.reloadAll();
      return res;
    } catch (err) {
      this._handleApiError(err);
      return null;
    } finally {
      this.savingBox = false;
      this._renderDraftStatus();
    }
  }

  _fitDraft(groundOnly) {
    const box=this._selectedFrameBox();
    if (!box || !this._isEditable()) return;
    const info=document.getElementById("fit-info");
    if(!groundOnly&&this.sceneToken.startsWith("v7-"))return this._safeFit(box);
    const fit=fitLidarBox(box,this.frameData.points_xyz,this.frameData.boxes,groundOnly);
    if (!fit.accepted) {
      info.textContent=fit.reason;
      return;
    }
    const before={box,draft:this.draftBox,dirty:this.draftDirty};
    this._editDraftGeometry({...box,center_lidar_xyz:fit.center,yaw_lidar_deg:fit.yaw});
    this.fitCompare={before,after:this.draftBox,showBefore:false};
    document.getElementById("btn-compare-fit").textContent="Xem trước khi fit";
    document.getElementById("btn-compare-fit").hidden=false;
    const shift=Math.hypot(...fit.center.map((x,i)=>x-box.center_lidar_xyz[i]));
    info.textContent=`${fit.reason} · Dịch ${shift.toFixed(2)} m · Nhấn K để lưu`;
  }

  _compareFit() {
    const comparison=this.fitCompare;
    if (!comparison || this._selectedFrameBox()?.track_id!==comparison.after.track_id) return;
    comparison.showBefore=!comparison.showBefore;
    this.draftBox=comparison.showBefore?comparison.before.draft:comparison.after;
    this.draftDirty=comparison.showBefore?comparison.before.dirty:true;
    this._applyFrameDisplayFilters();
    this._renderInspector();
    document.getElementById("btn-compare-fit").textContent=comparison.showBefore?"Xem sau khi fit":"Xem trước khi fit";
  }

  _frameTrackAbsence() {
    return this.frameData?.frame_absences?.find(a=>a.track_id===this.selectedTrackId);
  }

  _nearestAnchor() {
    const points=this.frameData?.trajectories?.[this.selectedTrackId] || [];
    return points.filter(p=>p.source==="keyframe" && p.review_state==="confirmed" && p.frame_index!==this.frameIndex)
      .sort((a,b)=>Math.abs(a.frame_index-this.frameIndex)-Math.abs(b.frame_index-this.frameIndex))[0];
  }

  _openAnchorDraft() {
    if (!this._isEditable() || !this.selectedTrackId || this._selectedFrameBox()) return;
    const ab=this._frameTrackAbsence();
    if (ab && ab.reason!=="outside") return;
    const previous=ab ? this.frameData.trajectories?.[this.selectedTrackId]?.filter(
      p=>p.source==="keyframe" && p.review_state==="confirmed" && p.frame_index<this.frameIndex).at(-1) : this._nearestAnchor();
    if (!previous) return showToast("Cần đặt mốc đầu tiên cho vật thể.", "error");
    this.stopPlay();
    this.draftBox={
      ...previous, source:"preview", frame_index:this.frameIndex, track_id:this.selectedTrackId,
      center_lidar_xyz:previous.center_lidar_xyz, source_anchors:[previous.frame_index], method_used:"hold", reappear:!!ab,
    };
    this.draftDirty=true;
    this._applyFrameDisplayFilters();
    this._renderInspector();
  }

  _toggleOccluded() {
    const box=this._selectedFrameBox();
    if (!this._isEditable() || !box) return;
    const value=box.visibility==="partial" || box.visibility==="heavy" ? "full" : "partial";
    document.getElementById("insp-visibility").value=value;
    this._readDraftFields();
    this._renderGuidance();
  }

  _outside() {
    const track=this.selectedTrackId;
    if (!this._isEditable() || !track) return;
    const absence = this._frameTrackAbsence();
    if (absence?.reason === "outside") return this._openAnchorDraft();
    if (absence) return;
    const future=(this.frameData?.trajectories?.[track] || []).filter(
      p=>p.source==="keyframe" && p.frame_index>=this.frameIndex);
    if (future[0]?.frame_index===this.frameIndex) return showToast("Khung này đã có mốc. Chọn khung tiếp theo để đánh dấu ngoài cảnh.","error");
    this._runTrackOp({
      op:"mark_absence",track_id:track,start_frame:this.frameIndex,
      end_frame:future.length ? future[0].frame_index-1 : this.sceneData.scene.frame_count-1,
      reason:"outside",
    });
  }

  async _deleteCurrentBox() {
    const box = this._selectedFrameBox();
    if (box?.isNew) return this.cancelDraft();
    if (!box || box.source === "preview" || !this.sceneData || !this.allowNavigation() || !window.confirm(box.source==="keyframe" ? "Bỏ mốc ở khung này và tính lại hộp nội suy?" : "Xóa riêng hộp ở khung này?")) return;
    try {
      await api.deleteBox(
        this.sceneToken,
        this.frameIndex,
        box.track_id,
        this.sceneData.scene.revision,
      );
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _propagate(direction) {
    if (!this.selectedTrackId || !this.sceneData || !this._isEditable() || !this._selectedFrameBox() || this.draftDirty || this._selectedFrameBox().source === "preview") return;
    const steps = Math.max(1, Math.min(20, Math.trunc(Number(document.getElementById("prop-steps").value)) || 2));
    await this._runTrackOp({
      op: "propagate",
      track_id: this.selectedTrackId,
      frame_index: this.frameIndex,
      direction,
      steps,
    });
  }

  async _runTrackOp(opPayload) {
    if (!this.sceneData || (opPayload.op !== "confirm_keyframe" && !this.allowNavigation())) return;
    const sceneToken = this.sceneToken;
    try {
      const res = await api.applyTrackOp(sceneToken, {
        ...opPayload,
        base_revision: this.sceneData.scene.revision,
      });
      if (this.sceneToken !== sceneToken) return;
      if (opPayload.op === "discover_intermediate") {
        showToast(
          `Discovered ${res.discovered_boxes || 0} proposal(s) in ${(res.discovered_tracks || []).length} track(s).`,
          "ok",
        );
      } else if (opPayload.op==="propagate" || opPayload.op==="interpolate") {
        const frames=res.changed_frames || [];
        showToast(frames.length ? (opPayload.op==="propagate"?"Ngoại suy":"Nội suy")+" · "+frames.length+" khung" : "Không có khung mới. Kiểm tra mốc và khoảng vắng.", "ok");
      } else {
        showToast(`Applied ${opPayload.op} (${res.changed_frames?.length || 0} frame(s)).`, "ok");
      }
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _handleUndo() {
    if (this.savingBox) return;
    if (this.draftDirty) {
      if (this.fitCompare?.after===this.draftBox) {
        const before=this.fitCompare.before;
        this.fitCompare=null;
        this.draftBox=before.draft;
        this.draftDirty=before.dirty;
        document.getElementById("btn-compare-fit").hidden=true;
        document.getElementById("fit-info").textContent="";
        this._applyFrameDisplayFilters();
        this._renderInspector();
        return;
      }
      this.cancelDraft();
      return;
    }

    if (!this.sceneData || !this.sceneData.undo_available || !this._isEditable()) return;
    try {
      const res = await api.undo(this.sceneToken, this.sceneData.scene.revision); this._event("undo");
      showToast(`Undid ${res.reverted_action}.`, "ok");
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _updateSettings(patch) {
    if (!this.allowNavigation()) return;
    if (!this.sceneData) return;
    try {
      await api.updateSceneSettings(this.sceneToken, {
        ...patch,
        base_revision: this.sceneData.scene.revision,
      });
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _executeWorkflow(action, reason = "") {
    if (!this.allowNavigation()) return;
    if (!this.sceneData) return;
    try {
      const res = await api.transitionWorkflow(this.sceneToken, {
        action,
        base_revision: this.sceneData.scene.revision,
        reason,
      });
      showToast(`Trạng thái mới · ${formatStatus(res.status)}`, "ok");
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _refreshQc(checkPoints) {
    if (!this.sceneToken) return;
    try {
      this.qcData = await api.runQc(this.sceneToken, checkPoints);
      this._renderQaPanel();
      if (checkPoints) {
        showToast(
          `Point-support QC finished (${this.qcData.summary.total} warning(s)).`,
          "info",
        );
      }
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _updateIssueStatus(issueId, status) {
    if (!this.allowNavigation()) return;
    if (!this.sceneData) return;
    try {
      await api.updateIssue(this.sceneToken, issueId, {
        status,
        base_revision: this.sceneData.scene.revision,
      });
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _endTrackHere() {
    if (!this._selectedFrameBox() || !this._isEditable() || !this.allowNavigation()) return;
    const track = this.sceneData.tracks.find(t => t.track_id === this.selectedTrackId);
    const end = this.sceneData.scene.frame_count - 1;
    if (!track || this.frameIndex >= end) return;
    const conflict = track.keyframe_frames.find(frame => frame > this.frameIndex);
    if (conflict !== undefined) {
      showToast(`Track còn mốc F${conflict}. Xử lý mốc đó trước khi kết thúc.`, "error");
      return;
    }
    if (!window.confirm(`Kết thúc ${track.track_id} tại F${this.frameIndex}? Hộp nháp phía sau sẽ bị thu hồi.`)) return;
    await this._runTrackOp({
      op: "mark_absence",
      track_id: track.track_id,
      start_frame: this.frameIndex + 1,
      end_frame: end,
      reason: "exited_scene",
    });
  }

  _openAbsenceModal() {
    if (!this.selectedTrackId || !this.sceneData) return;
    document.getElementById("absence-modal-title").textContent = `Mark Absence — ${this.selectedTrackId}`;
    document.getElementById("absence-start").value = String(this.frameIndex);
    document.getElementById("absence-end").value = String(
      Math.min(this.sceneData.scene.frame_count - 1, this.frameIndex + 1),
    );
    document.getElementById("absence-note").value = "";
    document.getElementById("dialog-absence")?.showModal();
  }

  _openReidModal() {
    if (!this.selectedTrackId || !this.sceneData) return;
    document.getElementById("reid-modal-title").textContent = `Resolve Re-ID — ${this.selectedTrackId}`;
    const sel = document.getElementById("reid-target-select");
    clearChildren(sel);
    const reids = (this.segmentsData?.reid_candidates || []).filter(
      (c) => c.track_id === this.selectedTrackId || c.target_track_id === this.selectedTrackId,
    );
    const added = new Set();
    for (const c of reids) {
      const partner = c.track_id === this.selectedTrackId ? c.target_track_id : c.track_id;
      if (!added.has(partner)) {
        sel.appendChild(el("option", { value: partner }, `${partner} [${c.kind}, ${c.distance_m}m]`));
        added.add(partner);
      }
    }
    for (const tr of this.sceneData.tracks) {
      if (tr.track_id !== this.selectedTrackId && !added.has(tr.track_id)) {
        sel.appendChild(
          el("option", { value: tr.track_id }, `${tr.track_id} (${tr.nuscenes_category}, F${tr.first_frame}–F${tr.last_frame})`),
        );
      }
    }
    document.getElementById("dialog-reid")?.showModal();
  }

  _openIssueModalWithPin(x, y) {
    this.pendingPin = x !== null && y !== null ? [Number(x.toFixed(2)), Number(y.toFixed(2))] : null;
    document.getElementById("issue-frame").value = String(this.frameIndex);
    document.getElementById("issue-track").value = this.selectedTrackId || "";
    document.getElementById("issue-comment").value = "";
    const pinInfo = document.getElementById("issue-pin-info");
    if (this.pendingPin) {
      pinInfo.hidden = false;
      pinInfo.textContent = `Pinned LiDAR XY: (${this.pendingPin[0]}, ${this.pendingPin[1]}) m`;
    } else {
      pinInfo.hidden = true;
    }
    document.getElementById("dialog-issue")?.showModal();
  }

  _openReasonModal(action, title, label) {
    this._reasonAction = action;
    document.getElementById("reason-title").textContent = title;
    document.getElementById("reason-label").textContent = label;
    document.getElementById("reason-input").value = "";
    document.getElementById("dialog-reason")?.showModal();
  }

  _openTrackModal(op) {
    if (!this.selectedTrackId || !this.sceneData) return;
    this._trackModalOp = op;
    document.getElementById("track-modal-title").textContent =
      op === "split" ? `Split ${this.selectedTrackId} at F${this.frameIndex}` : `Merge into ${this.selectedTrackId}`;
    document.getElementById("track-modal-split-wrap").hidden = op !== "split";
    document.getElementById("track-modal-merge-wrap").hidden = op !== "merge";
    if (op === "split") {
      document.getElementById("track-modal-new-id").value = "";
    } else {
      const sel = document.getElementById("track-modal-merge-select");
      clearChildren(sel);
      for (const tr of this.sceneData.tracks) {
        if (tr.track_id !== this.selectedTrackId) {
          sel.appendChild(
            el("option", { value: tr.track_id }, `${tr.track_id} (${formatCategoryShort(tr.nuscenes_category || tr.class_name)}, F${tr.first_frame}–F${tr.last_frame})`),
          );
        }
      }
    }
    document.getElementById("dialog-track-modal")?.showModal();
  }

  async _openAuditDialog() {
    if (!this.sceneToken) return;
    try {
      const res = await api.listEvents(this.sceneToken, 100);
      const list = document.getElementById("audit-event-list");
      clearChildren(list);
      for (const ev of res.events || []) {
        list.appendChild(
          el(
            "li",
            { class: "audit-row" },
            el("div", {}, el("strong", {}, ev.action), " · ", ev.summary),
            el("span", { class: "muted-text tabular" }, `rev ${ev.revision} · ${ev.actor} (${ev.role})`),
          ),
        );
      }
      document.getElementById("dialog-audit")?.showModal();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _openExportDialog() {
    document.getElementById("dialog-export")?.showModal();
    await this._loadExportPreview();
  }

  async _loadExportPreview() {
    if (!this.sceneToken) return;
    try {
      this.lastExport = await api.exportScene(this.sceneToken, this.exportFmt);
      this._renderExportDialogPayload();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  _renderExportDialogPayload() {
    if (!this.lastExport || !this.sceneData) return;
    document.getElementById("export-sha-label").textContent = `sha256: ${this.lastExport.sha256.slice(0, 16)}`;
    document.getElementById("export-json-code").textContent = JSON.stringify(
      this.lastExport.payload,
      null,
      2,
    );
    const canRelease =
      ["approved", "exported"].includes(this.sceneData.scene.status) &&
      ["reviewer", "admin"].includes(appState.role);
    document.getElementById("btn-export-release").hidden = !canRelease;
  }

  _resetCameras() {
    this.viewer3d?.reset();
    document.getElementById("lidar-preset").value = "perspective";
  }

  _showLidar() {
    if (this.largeCamera) document.getElementById("zoom-out").click();
    dispatchEvent(new Event("egoflow-show-lidar"));
  }

  _focusSelected() {
    const box = this._selectedFrameBox();
    if (!box) return;
    this._showLidar();
    if (this.lidarMode === "overview") {
      document.querySelector('[data-lidar-mode="annotation"]').click();
    }
    this.viewer3d?.focus(box);
  }

  _handleApiError(err) {
    if (err?.code === "revision_conflict") {
      document.getElementById("conflict-banner").hidden = false;
    }
    showToast(err?.message || "Operation failed.", "error");
  }
}
