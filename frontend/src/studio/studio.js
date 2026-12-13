import { playback, boxReadout, classChoices, guidance, auditRows, timeline, workflow, trackRows, quality, inspection, segments, sceneMetrics } from "./editorState";
import { fitLidarBox } from "./lidar-fit.js";
import {renderCamera, renderSections} from "./projections.js";
/* 3D Labeling Studio, Risk-Ranked Segment Review & QA/QC controller (#/scenes/<token>). */

import { api } from "./api";
import { bindDialogs, confirmAction, dialogFeedback } from "./dialogActions";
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
  needs_anchors: "Two confirmed anchors required",
  disabled: "Disabled at last anchor",
  unset: "Last anchor not configured",
  disconnected: "An absence separates the last two anchors",
  invalid_timestamps: "Invalid anchor timestamps",
  four_frames: "4-frame limit",
  anchor_gap: "anchor interval",
  two_seconds: "2-second limit",
  scene_end: "end of scene",
  track_end: "end of track",
  absence: "absence interval",
  obstructed: "Predicted frames have existing or deleted boxes",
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
  constructor(signal) {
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
    this.rearSection = true;
    this.research = new ResearchPanel(this);
    this._bindEvents(signal);
  }

  _bindEvents(signal) {
    bindDialogs(signal, () => this.stopPlay());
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

    document.getElementById("tracks-in-frame").addEventListener("change", () => this._renderTrackList());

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
    const cameraChoice = document.getElementById("camera-choice");
    const changeCamera = () => {
      this.largeCamera = null;
      renderCamera(this, this._selectedFrameBox());
    };
    cameraChoice.onchange = () => {
      cameraChoice.blur();
      changeCamera();
    };
    const showGrid = () => {
      cameraChoice.value = "";
      changeCamera();
    };
    document.getElementById("zoom-out").onclick = showGrid;
    addEventListener("egoflow-reset-layout", showGrid, { signal });
    document.getElementById("btn-reset-cam")?.addEventListener("click", () => this._resetCameras());
    document.getElementById("btn-focus-box")?.addEventListener("click", () => this._focusSelected());
    document.getElementById("btn-undo")?.addEventListener("click", () => this._handleUndo());
    document.getElementById("btn-conflict-reload")?.addEventListener("click", () => {
      if (this.allowNavigation()) this.reloadAll();
    });
    document.getElementById("btn-retry-frame").addEventListener("click", () => this.loadFrame(this.frameIndex));

    document.getElementById("btn-discover-intermediate")?.addEventListener("click", async () => {
      if (await confirmAction("Generate proposals for the whole scene?", "Trees and structures may create false positives. New proposals will be unclassified.", "Generate proposals")) {
        this._runTrackOp({ op: "discover_intermediate" });
      }
    });
    document.getElementById("btn-accept-frame-prelabels")?.addEventListener("click", async () =>
      await confirmAction("Approve proposals in this frame?", `All proposals at F${this.frameIndex} will become anchors.`, "Approve proposals") && this._runTrackOp({ op: "accept_prelabels", scope: "frame", frame_index: this.frameIndex }),
    );
    document.getElementById("btn-accept-scene-prelabels")?.addEventListener("click", async () =>
      await confirmAction("Approve all scene proposals?", "Every proposal in every frame will become an anchor.", "Approve all") && this._runTrackOp({ op: "accept_prelabels", scope: "scene", keyframe_stride: 1 }),
    );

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
    }, { signal });
    addEventListener("egoflow-keyframe", (event) => this._jumpKeyframe(event.detail), { signal });
    addEventListener("beforeunload", (event) => {
      if (this.draftDirty || this.savingBox) {
        event.preventDefault();
        event.returnValue = true;
      }
    }, { signal });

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
    document.getElementById("btn-op-delete-track")?.addEventListener("click", async () => {
      const track = this.sceneData?.tracks.find(t => t.track_id === this.selectedTrackId);
      if (track && await confirmAction("Delete entire track?",
        `Delete all boxes and anchors for ${trackName(track)} from F${track.first_frame} to F${track.last_frame}.`,
        "Delete track", true)) this._runTrackOp({ op: "delete_track", track_id: track.track_id });
    });

    document.getElementById("btn-op-split")?.addEventListener("click", () => this._openTrackModal("split"));
    document.getElementById("btn-op-merge")?.addEventListener("click", () => this._openTrackModal("merge"));

    document.getElementById("form-absence")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this.selectedTrackId) return;
      const sf = Number(document.getElementById("absence-start").value);
      const ef = Number(document.getElementById("absence-end").value);
      if (ef < sf) {
        dialogFeedback(document.getElementById("dialog-absence"), "End frame must be at or after start frame.", true);
        document.getElementById("absence-end").focus();
        return;
      }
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
    document.getElementById("form-issue")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const dialog = document.getElementById("dialog-issue");
      const submit = document.getElementById("issue-submit");
      if (submit.disabled || !this.sceneData) return;
      const comment = document.getElementById("issue-comment");
      if (!comment.value.trim()) {
        dialogFeedback(dialog, "Describe the issue before submitting.", true);
        comment.focus();
        return;
      }
      if (!this.allowNavigation()) return;
      submit.disabled = true;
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
        showToast("Issue created.", "ok");
        await this.reloadAll();
      } catch (err) {
        if (dialog.open && err?.code !== "revision_conflict")
          dialogFeedback(dialog, err.message || "Could not create issue. Try again.", true);
        else this._handleApiError(err);
      } finally {
        submit.disabled = false;
      }
    });

    document.getElementById("form-reason")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!this._reasonAction || !this.sceneData) return;
      const input = document.getElementById("reason-input");
      const reason = input.value.trim();
      if (!reason && input.required) {
        dialogFeedback(document.getElementById("dialog-reason"), "Enter a reason.", true);
        input.focus();
        return;
      }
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
          b.setAttribute("aria-pressed", String(b === btn));
        });
        this._loadExportPreview();
      });
    });

    document.getElementById("btn-export-copy")?.addEventListener("click", async () => {
      if (!this.lastExport) return;
      try {
        await navigator.clipboard.writeText(JSON.stringify(this.lastExport.payload, null, 2));
        dialogFeedback(document.getElementById("dialog-export"), "JSON copied.");
      } catch {
        dialogFeedback(document.getElementById("dialog-export"), "Copy failed. Download the JSON file instead.", true);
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
      if (!this.sceneData || !this.lastExport) return;
      const dialog = document.getElementById("dialog-export");
      if (!await confirmAction("Publish final labels?", `Export labels for scene ${this.sceneData.scene.name} in the selected format.`, "Publish")) return;
      const request = this.exportRequest;
      document.getElementById("btn-export-release").disabled = true;
      try {
        const res = await api.releaseScene(this.sceneToken, {
          format: this.exportFmt,
          base_revision: this.sceneData.scene.revision,
        });
        await this.reloadAll();
        if (request !== this.exportRequest || !dialog.open) return;
        this.lastExport = res;
        this._renderExportDialogPayload();
        dialogFeedback(dialog, `Published revision ${res.sha256.slice(0, 10)}.`);
      } catch (err) {
        if (request === this.exportRequest) this._handleApiError(err);
      } finally {
        document.getElementById("btn-export-release").disabled = false;
      }
    });

    // Global keyboard shortcuts (strictly disabled when typing or dialog open)
    window.addEventListener("keydown", (ev) => {
      if (!this.sceneToken) return;
      if (this.cancelSectionGesture) {
        if (ev.key === "Escape") {
          ev.preventDefault();
          this.cancelSectionGesture();
        }
        return;
      }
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
      if (document.querySelector("dialog[open], #workspace-settings:popover-open, #lidar-settings:popover-open, #lidar-views:popover-open, #section-settings:popover-open")) return;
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
        if (!ev.repeat) this.togglePlay();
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
    }, { signal });
  }

  _switchLeftTab(tabName) {
    this.leftTab = tabName;
    document.querySelectorAll(".rail-tab[data-rail]").forEach((b) => {
      const active = b.dataset.rail === tabName;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
      b.tabIndex = active ? 0 : -1;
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
    document.getElementById("camera-choice").value = "";
    this._clearDraft();
    this.sceneToken = sceneToken;
    this.previewDismissed = false;
    this.frameIndex = 0;
    this.selectedTrackId = null;
    this.classFilter = "all";
    document.getElementById("track-filter-input").value = "";
    document.getElementById("tracks-in-frame").checked = false;
    this._switchLeftTab("tracks");
    this._populateClassSelect();
    this.initViewer();
    this.setTool("select");
    document.getElementById("studio-crumb").hidden = false;
    document.getElementById("studio-workflow-actions").hidden = false;
    await this.reloadAll();
    await this.research.enter(sceneToken);
  }

  leave() {
    workflow.publish(null);
    timeline.publish(null);
    trackRows.publish(null);
    for (const panel of [inspection, quality, segments, sceneMetrics]) panel.publish(null);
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
    const counts = this.sceneData?.class_counts_scene || {};
    const options = Array.from(draw.options, ({value, label}) => ({value, label, count: counts[value] || 0}));
    const updateChoices = () => classChoices.publish({
      scene: this.sceneToken,
      options,
      selected: draw.value,
      choose: (value) => {
        draw.value = value;
        draw.dispatchEvent(new Event("change"));
        this._switchLeftTab("tracks");
        document.getElementById("tab-tracks").focus();
      },
    });
    updateChoices();
    draw.style.borderLeft = "6px solid "+getClassColor(draw.value);
    draw.onchange = () => {
      draw.style.borderLeftColor=getClassColor(draw.value);
      updateChoices();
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
    const trackSel = document.getElementById("class-filter-select");
    if (trackSel) {
      const prev = this.classFilter;
      clearChildren(trackSel);
      trackSel.appendChild(el("option", { value: "all" }, "All classes"));
      for (const cat of categories) {
        const label = cat === "proposal.class_agnostic" ? "Unclassified" : formatCategoryShort(cat);
        trackSel.appendChild(el("option", { value: cat, title: cat }, `${label} (${counts[cat]})`));
      }
      if (prev !== "all" && !categories.includes(prev)) {
        this.classFilter = "all";
      }
      trackSel.value = this.classFilter;
    }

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
      } catch {
        showToast("Full screen unavailable. Enlarge the LiDAR pane instead.", "error");
      }
    });
    document.addEventListener("fullscreenchange", () => {
      const active = document.fullscreenElement === canvasPane;
      const title = active ? "Exit LiDAR full screen" : "Full-screen LiDAR";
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
        showToast("Claim the scene before drawing.", "error");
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
    const hint = document.getElementById("draw-hint");
    hint.hidden = tool === "select";
    hint.textContent = tool === "pin"
      ? "Click to pin an issue · Esc to cancel"
      : "Drag from rear to front · Esc to cancel";
    this.tool = tool;
    document.querySelectorAll("[data-tool]").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.tool === tool));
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
    const inFrame = document.getElementById("tracks-in-frame").checked
      ? new Set(this._frameBoxes().map(box => box.track_id)) : null;
    return tracks.filter((t) => {
      if (inFrame && !inFrame.has(t.track_id)) return false;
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

    const tlCount = document.getElementById("timeline-box-count");
    if (tlCount) {
      tlCount.textContent = `Frame: ${visFrameBoxes} / ${allFrameBoxes} · Object: ${filteredTracks} / ${totalTracks}`;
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
    boxReadout.publish(null);
    renderSections(this, null);
    this._renderInspector();
    const loading = document.getElementById("frame-message");
    loading.hidden = false;
    loading.firstElementChild.textContent = `Loading F${clamped}…`;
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
      loading.firstElementChild.textContent = `Could not load F${clamped}.`;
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
    if (!this.sceneData || this.sceneData.scene.frame_count < 2 || !this.allowNavigation()) return;
    playback.publish(true);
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
    playback.publish(false);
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
    const name = document.getElementById("studio-scene-name");
    name.textContent = name.title = sc.name;
    const stCell = document.getElementById("studio-status-cell");
    stCell.textContent = formatStatus(sc.status);
    stCell.dataset.status = sc.status;
    document.getElementById("studio-rev-label").textContent = `rev ${sc.revision}`;

    const editable = this._isEditable();
    for (const id of ["toggle-auto-interp","select-curve-mode"]) document.getElementById(id).disabled = !editable;
    document.getElementById("btn-tool-draw").disabled = !editable;
    const lockedBanner = document.getElementById("locked-banner");
    lockedBanner.hidden = editable;
    if (!editable) {
      document.getElementById("locked-banner-text").textContent =
        ["todo", "pre_labeled"].includes(sc.status) ? "Claim the scene to start annotating." : formatStatus(sc.status);
    }

    document.getElementById("btn-undo").disabled = !editable || !this.sceneData.undo_available;
    const discBtn = document.getElementById("btn-discover-intermediate");
    if (discBtn) discBtn.disabled = !editable;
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
    if (!this.sceneData) return;
    workflow.publish({
      status: this.sceneData.scene.status,
      reviewer: ["reviewer", "admin"].includes(appState.role),
      execute: action => this._executeWorkflow(action),
      askReason: (action, title, reason) => this._openReasonModal(action, title, reason),
    });
  }

  _renderTrackList() {
    if (!this.sceneData) return;
    const total = this.sceneData.tracks.length;
    const tracks = this._filteredSceneTracks();
    const search = document.getElementById("track-filter-input");
    const scope = document.getElementById("tracks-in-frame");
    const filtered = scope.checked || this.classFilter !== "all" || Boolean(search.value.trim());
    document.getElementById("tracks-count").textContent = filtered ? `${tracks.length}/${total}` : String(total);
    this._renderCounters();
    trackRows.publish({
      tracks, filtered,
      anchors: this.sceneData.tracks.find(t => t.track_id === this.selectedTrackId)?.keyframe_frames || [],
      clearFilters: () => {
        scope.checked = false;
        search.value = "";
        const select = document.getElementById("class-filter-select");
        select.value = "all";
        select.dispatchEvent(new Event("change"));
        search.focus();
      },
      selected: this.selectedTrackId,
      emptyMessage: total ? "No matching objects." : this.draftBox?.isNew ? "Unsaved new box" : "Choose a class and press N to draw.",
      select: async (track, clicks) => {
        if (!this._selectTrack(track.track_id) || !clicks) return;
        const now = performance.now();
        const twice = clicks === 2 || (this.lastRow?.track === track && now - this.lastRow.time < 450);
        this.lastRow = twice ? null : {track, time: now};
        if (!twice) return;
        if (!this._selectedFrameBox()) await this.loadFrame(track.first_frame);
        if (this.selectedTrackId === track.track_id) this._focusSelected();
      },
    });
  }

  _reviewContext() {
    return {
      scene: this.sceneToken,
      names: new Map(this.sceneData.tracks.map(t => [t.track_id, trackName(t)])),
      jump: (id, frame) => {
        if (!this.allowNavigation()) return;
        this.stopPlay();
        if (id && this.classFilter !== "all") {
          const track = this.sceneData.tracks.find(t => t.track_id === id);
          if (track && (track.nuscenes_category || track.class_name) !== this.classFilter) {
            this.classFilter = "all";
            document.getElementById("class-filter-select").value = "all";
            showToast("Class filter cleared to display " + trackName(track) + ".", "info");
          }
        }
        this.selectedTrackId = id || null;
        this.loadFrame(frame);
      },
    };
  }

  _renderSegmentsPanel() {
    const segs = this.segmentsData?.segments || [];
    const summary = this.segmentsData?.summary || {};
    const reids = this.segmentsData?.reid_candidates || [];
    const intermediates = this.segmentsData?.intermediate_proposals || [];
    const editable = this._isEditable();

    const tabCount = document.getElementById("segments-count");
    if (tabCount) tabCount.textContent = String(summary.unreviewed_segments ?? segs.length);
    const scene = this.sceneData;
    const context = this._reviewContext();
    const counts = scene.class_counts_scene || {};
    segments.publish({
      ...context,
      revision: scene.scene.revision,
      categories: Object.keys(counts).sort().map(value => ({
        value, label: (value === "proposal.class_agnostic" ? "Unclassified" : formatCategoryShort(value)) + " (" + counts[value] + ")",
      })),
      review: (category, risk, preview) => this._runBatchReview(context.scene, scene.scene.revision, category, risk, preview),
      list: segs, candidates: reids, intermediate: intermediates, editable,
      unreviewed: summary.unreviewed_segments ?? 0,
      resolve: (candidate, action) => this._runTrackOp({
        op: "resolve_reid", track_id: candidate.track_id, target_track_id: candidate.target_track_id, action,
      }),
      accept: seg => this._runTrackOp({
        op: "accept_segment", track_id: seg.track_id, start_frame: seg.start_frame, end_frame: seg.end_frame,
      }),
    });
  }

  async _runBatchReview(token, revision, category, risk, preview) {
    const current = () => token === this.sceneToken && revision === this.sceneData?.scene.revision;
    if (!current()) return null;
    if (preview && (!this._isEditable() || !this.allowNavigation())) return null;
    const payload = { preview: !preview, action: "approve", max_risk_score: risk };
    if (category !== "all") payload.class_names = [category];
    if (preview) {
      payload.base_revision = preview.revision;
      payload.segment_ids = preview.matched_segment_ids;
    }
    try {
      const res = await api.batchReviewSegments(token, payload);
      if (!current()) return null;
      if (!preview && res.revision === revision) return res;
      if (preview) {
        showToast(`Approved ${res.affected_box_count} boxes for ${res.affected_track_ids.length} objects.`, "ok");
      } else {
        showToast("Scene changed. Preview again.", "info");
      }
      await this.reloadAll();
    } catch (err) {
      if (current()) this._handleApiError(err);
    }
    return null;
  }

  _renderQaPanel() {
    const issues = this.sceneData?.issues || [];
    const warnings = this.qcData?.warnings || [];
    const openIssues = issues.filter((i) => i.status === "open");
    document.getElementById("qa-count").textContent = String(openIssues.length + warnings.length);
    quality.publish({
      ...this._reviewContext(),
      issues, warnings, groups: this.qcData?.review_units || [],
      checkPoints: () => this._refreshQc(),
      report: () => this._openIssueModalWithPin(null, null),
      update: (id, status) => this._updateIssueStatus(id, status),
    });
  }

  _renderSceneMetrics() {
    if (!this.sceneData) return;
    const m = this.sceneData.metrics;
    const rs = this.sceneData.review_summary || {};
    const rows = [
      `Boxes: ${m.total_boxes} (${rs.confirmed || 0} anchor, ${rs.reviewed_accepted || 0} reviewed, ${rs.unreviewed_draft || 0} draft)`,
      `Object: ${m.track_count} · Needs class: ${rs.needs_categorization || 0} · Issues: ${m.open_issues}`,
      `Duration: ${formatElapsed(this.sceneData.elapsed_s)} · Missing sensors: ${(this.sceneData.missing_sensor_frames || []).length}`,
      `Active work: ${formatDuration(m.active_s)} (Labeler ${formatDuration(m.labeler_active_s)} / QA ${formatDuration(m.reviewer_active_s)})`,
    ];
    sceneMetrics.publish(rows);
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
    this._renderCounters();
    // Build selected-track timeline markers (anchors, reviewed, drafts, absences, suggested review frames)
    const trajMap = new Map();
    const absentFrames = new Set();
    const suggestedFrames = new Set();
    let trackLabel;
    const selectedPreview = this._selectedFrameBox()?.source === "preview";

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
      if (tr) trackLabel = `${trackName(tr)} · ${tr.keyframe_count} anchors`;
    }
    timeline.publish({
      frame: this.frameIndex, max: this.sceneData.scene.frame_count - 1,
      elapsed: this.frameData.elapsed_s, duration: this.sceneData.elapsed_s,
      sensorMissing: this.frameData.sensor_available === false,
      selected: Boolean(this.selectedTrackId), preview: selectedPreview, trackLabel,
      points: trajMap, absent: absentFrames, suggested: suggestedFrames,
      frames: this.sceneData.frames,
      jump: index => this.loadFrame(index),
    });
  }

  _renderGuidance() {
    const box = this._selectedFrameBox();
    if (box) document.getElementById("insp-track-id").style.setProperty("--class-color", getClassColor(box.nuscenes_category || box.class_name));
    renderCamera(this, box);
    renderSections(this, box);
    let message = "Select an object or draw a box to set the first anchor.";
    if (box && !this.supportCount) {
      message = "No LiDAR points in this box. Inspect adjacent scans before setting an anchor.";
    } else if (box?.source === "preview") {
      message = box.method_used === "sample_scan_match"
        ? "Draft aligned to the LiDAR cluster. Verify it and press K to save."
        : "Draft holds its global position. Align to the cluster and press K.";
    } else if (box?.source === "keyframe") {
      message = "Keep the same ID and choose another frame for the next anchor.";
    } else if (box) {
      message = this.frameData.frame.camera_channels.length
        ? "Check the image and LiDAR before setting an anchor."
        : "Align the box to LiDAR in all three views.";
    }
    if (["todo","pre_labeled"].includes(this.sceneData.scene.status)) message = "Claim the scene to start editing.";
    else if (!this._isEditable()) message = "View mode. Check each object before approval.";
    const absence=this._frameTrackAbsence();
    const quick=document.getElementById("track-quick");
    quick.hidden=!this.selectedTrackId || !this._isEditable();
    
    document.getElementById("btn-track-occluded").hidden=!box;
    document.getElementById("btn-track-occluded").setAttribute("aria-pressed",String(["partial","heavy"].includes(box?.visibility)));
    document.getElementById("outside-label").textContent = absence?.reason === "outside" ? "Reappear" : "Outside";
    document.getElementById("btn-restore-box").hidden=absence?.reason!=="deleted_box";
    for (const id of ["btn-fit-points","btn-fit-ground"]) document.getElementById(id).hidden=!box;
    if (!box && this.selectedTrackId) message=absence?.reason==="outside"
      ? "Outside in this frame. When the object returns, click Reappear, adjust the box and press K."
      : absence?.reason==="exited_scene" ? "Track ended before this frame."
      : absence?.reason==="deleted_box" ? "Only this frame’s box was deleted." : "Press K for a draft from the nearest anchor. Adjust it and press K again to save.";

    const text = this.draftDirty ? "Unsaved box. Press K to set an anchor or Esc to revert." : message;
    const tail = this.frameData?.tail_status?.[this.selectedTrackId];
    const tailInfo = document.getElementById("tail-status");
    tailInfo.hidden = !tail;
    if (tail) {
      const reason = TAIL_REASONS[tail.reason];
      tailInfo.textContent = tail.frames.length
        ? `Prediction ${compactFrameRanges(tail.frames)} · stops at ${reason}`
        : reason;
      if (tail.reviewed_frames?.length) {
        tailInfo.textContent += ` · Approved ${compactFrameRanges(tail.reviewed_frames)}`;
      }
      if (!this.sceneData.scene.auto_interpolate) {
        tailInfo.textContent += " · Auto-interpolation off. Select Recompute when anchors are ready.";
      }
    }
    const canSuggest = !this.draftDirty && this._isEditable() && box?.source === "keyframe"
      && this.frameIndex + 1 < this.sceneData.scene.frame_count;
    guidance.publish(canSuggest
      ? {text, action: {label: "Suggest review frame", run: () => this._suggestReview(box)}}
      : {text});
  }

  async _suggestReview(box) {
    const scene = this.sceneToken;
    const frame = this.frameIndex;
    try {
      const response = await fetch(`/api/scenes/${encodeURIComponent(scene)}/suggest-review/${encodeURIComponent(box.track_id)}?frame=${frame}`);
      const answer = await response.json();
      if (this.sceneToken !== scene || this.frameIndex !== frame || this.selectedTrackId !== box.track_id || this.draftDirty) return;
      if (answer.status !== "inspection_only") {
        guidance.publish({text: this.frameData?.lidar_assist ? "Too few points or segment limit reached. Review manually." : "A suggestion needs two confirmed anchors and supporting LiDAR points."});
        return;
      }
      guidance.publish({
        text: answer.engine && answer.reasons?.length ? answer.reasons[0] : "Review suggestion only. Labels remain unconfirmed.",
        action: {
          label: `Open F${answer.frame_index} (${answer.elapsed_s >= 0 ? "+" : ""}${answer.elapsed_s.toFixed(2)} s)`,
          run: () => this.loadFrame(answer.frame_index),
        },
      });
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
    document.getElementById("workspace-keyframe-actions").hidden = (!box && !canStart) || !this._isEditable();
    document.getElementById("btn-next-anchor").hidden = !canStart;
    document.getElementById("btn-confirm-keyframe").hidden = !box;
    document.getElementById("anchor-context").textContent = canStart
      ? "F"+anchor.frame_index+" → F"+this.frameIndex : box ? trackName(box)+" · F"+this.frameIndex : "";
    document.getElementById("enable-short-tail").parentElement.hidden = !box;
    document.getElementById("btn-end-track-here").hidden =
      !box || !this._isEditable() || this.frameIndex >= this.sceneData.scene.frame_count - 1;

    if (!box) {
      this._renderDraftStatus();
      emptyEl.hidden = false;
      activeEl.hidden = true;
      document.getElementById("track-more").hidden = true;
      return;
    }
    emptyEl.hidden = true;
    activeEl.hidden = false;

    const heading = document.getElementById("insp-track-id");
    if (heading.dataset.track !== box.track_id) {
      heading.dataset.track = box.track_id;
      heading.closest(".studio-right").scrollTop = 0;
    }
    heading.textContent = trackName(box);
    document.getElementById("insp-track-id").title = box.isNew ? "" : box.track_id;
    document.getElementById("track-more").hidden = !!box.isNew;
    document.getElementById("insp-source-tag").textContent =
      box.source === "prelabel" && box.score != null ? "Proposal " + box.score.toFixed(2) :
      box.source === "keyframe" ? (box.attributes?.research_seed ? "Reference anchors" : "Anchor saved") :
      ({interpolated:"Interpolation", propagated:"Prediction", preview:"Preview"})[box.source] || "";

    inspection.publish({...box});

    this._populateInspectorFields(box);
    this._renderDraftStatus();
    const editable = this._isEditable();
    document.querySelectorAll("#inspector-active :is(input, select, button), #track-more button, #btn-delete-box").forEach((ctrl) => {
      ctrl.disabled = !editable;
    });
    const preview = box.source === "preview";
    for (const id of ["btn-delete-box", "btn-op-reject-box", "btn-prop-fwd", "btn-prop-back"]) {
      document.getElementById(id).hidden = preview || !editable;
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
    status.textContent = this.savingBox ? "Saving…" : this.draftDirty || isPreview ? "Unsaved" : "Synced";
    status.title = hold ? `Hold position from F${box.source_anchors[0]} · unsaved` : status.textContent;
    status.dataset.dirty = String(this.draftDirty || isPreview);
    status.dataset.saving = String(this.savingBox);
    document.getElementById("btn-cancel-draft").hidden = (!this.draftDirty && !isPreview) || this.savingBox;
    document.getElementById("btn-undo").disabled=!this._isEditable() || !(this.draftDirty || this.sceneData?.undo_available);
    const anchors = this.frameData?.trajectories?.[this.selectedTrackId]?.filter(p=>p.source==="keyframe") || [];
    document.getElementById("manual-tail").hidden = !box || isPreview || this.draftDirty || this.savingBox;
    document.getElementById("btn-op-interp").hidden = anchors.length<2 || this.draftDirty || this.savingBox || !this._isEditable();
    document.getElementById("toggle-auto-interp-active").disabled = this.draftDirty || this.savingBox || !this._isEditable();
    document.getElementById("btn-confirm-keyframe").disabled = this.savingBox || !this._isEditable();
    document.getElementById("select-curve-mode-active").disabled = this.draftDirty || this.savingBox || !this._isEditable();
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
    if (!window.confirm("Discard unsaved edits to this box?")) return false;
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

  _editDraftGeometry(box, rotation) {
    const original = this._selectedFrameBox();
    if (this.savingBox || box.frame_index !== this.frameIndex || box.track_id !== original?.track_id) return;
    this.stopPlay();
    this.draftDirty = true;
    this.draftBox = {
      ...box, center_lidar_xyz: [...box.center_lidar_xyz], size_wlh: [...box.size_wlh],
      rotation_lidar_wxyz: rotation ?? lidarRotationAtYaw(original, box.yaw_lidar_deg),
    };
    this._applyFrameDisplayFilters();
    this._populateInspectorFields(this.draftBox);
    this._renderDraftStatus();
  }

  async _confirmKeyframe() {
    const box = this._selectedFrameBox();
    if (!box || box.frame_index !== this.frameIndex || !this._isEditable() || this.savingBox) return;
    if (this.supportCount === 0 && !await confirmAction("Box contains no LiDAR points",
      "Check nearby scans and images. Only confirm a box supported by LiDAR.", "Continue")) return;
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
            updated ? `Recompute ${updated}. Maximum center shift ${maxShift.toFixed(2)} m.` : "",
            removed ? `Withdraw draft boxes at ${removed}.` : "",
          ].filter(Boolean).join("\n");
          if (!await confirmAction(`Set anchor for ${trackName(box)} at F${this.frameIndex}?`,
            detail || "No other boxes to update.", "Set anchor")) return;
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
        if (report) showToast("Enter an object class.", "error");
        return null;
      }
    }
    const visibility = document.getElementById("insp-visibility")?.value || "full";
    const [x, y, z, w, l, h, yaw] = ["x", "y", "z", "w", "l", "h", "yaw"]
      .map((field) => document.getElementById(`insp-${field}`).valueAsNumber);
    if (![x, y, z, w, l, h, yaw].every(Number.isFinite) || [w, l, h].some(v => v < 0.05 || v > 40)) {
      if (report) showToast("Enter valid coordinates and yaw. Dimensions must be 0.05–40 m.", "error");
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

  async _fitDraft(groundOnly) {
    const box=this._selectedFrameBox();
    if (!box || !this._isEditable()) return;
    const info=document.getElementById("fit-info");
    const frame = this.frameData;
    const request = this.fitRequest = Symbol();
    let fit;
    if (frame.lidar_assist && !groundOnly) {
      this.stopPlay();
      const initial = JSON.stringify(box);
      try {
        const response = await fetch(`/api/scenes/${encodeURIComponent(this.sceneToken)}/lidar-fit`, {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({frame_index:this.frameIndex, track_id:box.track_id,
            nuscenes_category:box.nuscenes_category, center_xyz:box.center_lidar_xyz,
            size_wlh:box.size_wlh, rotation_wxyz:box.rotation_lidar_wxyz,
            track_scan:box.source==="propagated" && !this.draftDirty}),
        });
        fit = await response.json();
        if (!response.ok) throw new Error(fit.message || "Could not fit box");
      } catch (err) {
        if (frame===this.frameData && request===this.fitRequest) this._handleApiError(err);
        return;
      }
      if (frame!==this.frameData || request!==this.fitRequest || this.savingBox ||
          !this._isEditable() || initial!==JSON.stringify(this._selectedFrameBox())) return;
    } else {
      fit=fitLidarBox(box,frame.points_xyz,frame.boxes,groundOnly);
    }
    if (!fit.accepted) {
      info.textContent=fit.reason;
      return;
    }
    const before={box,draft:this.draftBox,dirty:this.draftDirty};
    this._editDraftGeometry({...box,center_lidar_xyz:fit.center,size_wlh:fit.size ?? box.size_wlh,yaw_lidar_deg:fit.yaw}, fit.rotation);
    this.fitCompare={before,after:this.draftBox,showBefore:false};
    document.getElementById("btn-compare-fit").textContent="Before fit";
    document.getElementById("btn-compare-fit").hidden=false;
    const shift=Math.hypot(...fit.center.map((x,i)=>x-box.center_lidar_xyz[i]));
    info.textContent=`${fit.reason} · Shift ${shift.toFixed(2)} m · Press K to save`;
  }

  _compareFit() {
    const comparison=this.fitCompare;
    if (!comparison || this._selectedFrameBox()?.track_id!==comparison.after.track_id) return;
    comparison.showBefore=!comparison.showBefore;
    this.draftBox=comparison.showBefore?comparison.before.draft:comparison.after;
    this.draftDirty=comparison.showBefore?comparison.before.dirty:true;
    this._applyFrameDisplayFilters();
    this._renderInspector();
    document.getElementById("btn-compare-fit").textContent=comparison.showBefore?"After fit":"Before fit";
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
    if (!previous) return showToast("Set the first anchor for this object.", "error");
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
    if (future[0]?.frame_index===this.frameIndex) return showToast("This frame already has an anchor. Choose the next frame to mark Outside.","error");
    this._runTrackOp({
      op:"mark_absence",track_id:track,start_frame:this.frameIndex,
      end_frame:future.length ? future[0].frame_index-1 : this.sceneData.scene.frame_count-1,
      reason:"outside",
    });
  }

  async _deleteCurrentBox() {
    const box = this._selectedFrameBox();
    if (box?.isNew) return this.cancelDraft();
    if (!box || box.source === "preview" || !this.sceneData || !this.allowNavigation()) return;
    const anchor = box.source === "keyframe";
    if (!await confirmAction(`${anchor ? "Remove anchor" : "Delete box"} at F${this.frameIndex}?`,
      anchor ? `Interpolated boxes for ${trackName(box)} will be recalculated.` : `Delete only the box for ${trackName(box)} in this frame.`,
      anchor ? "Remove anchor" : "Delete box", true)) return;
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
          `Found ${res.discovered_boxes || 0} proposals across ${(res.discovered_tracks || []).length} tracks.`,
          "ok",
        );
      } else if (opPayload.op === "confirm_keyframe") {
        showToast(`Saved anchor F${opPayload.frame_index} · Updated ${res.changed_frames?.length || 0} frames`, "ok");
      } else if (opPayload.op==="propagate" || opPayload.op==="interpolate") {
        const frames=res.changed_frames || [];
        showToast(frames.length ? (opPayload.op==="propagate"?"Extrapolate":"Interpolation")+" · "+frames.length+" frames" : "No new frames. Check anchors and absences.", "ok");
      } else {
        showToast(`Updated ${res.changed_frames?.length || 0} frames.`, "ok");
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
      await api.undo(this.sceneToken, this.sceneData.scene.revision);
      showToast("Last change undone.", "ok");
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
      showToast(`New status · ${formatStatus(res.status)}`, "ok");
      await this.reloadAll();
    } catch (err) {
      this._handleApiError(err);
    }
  }

  async _refreshQc() {
    const scene = this.sceneData;
    if (!scene) return;
    try {
      const data = await api.runQc(this.sceneToken, true);
      if (scene !== this.sceneData) return;
      this.qcData = data;
      this._renderQaPanel();
      showToast(`LiDAR checked · ${data.summary.total} warnings`, "info");
    } catch (err) {
      if (scene === this.sceneData) this._handleApiError(err);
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
      showToast(`Track still has an anchor at F${conflict}. Resolve it before ending the track.`, "error");
      return;
    }
    if (!await confirmAction(`End track ${trackName(track)} at F${this.frameIndex}?`, "Later drafts will be withdrawn.", "End track", true)) return;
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
    document.getElementById("absence-modal-title").textContent = `Mark absent · ${this.selectedTrackId}`;
    for (const id of ["absence-start", "absence-end"]) {
      document.getElementById(id).max = String(this.sceneData.scene.frame_count - 1);
    }
    document.getElementById("absence-start").value = String(this.frameIndex);
    document.getElementById("absence-end").value = String(
      Math.min(this.sceneData.scene.frame_count - 1, this.frameIndex + 1),
    );
    document.getElementById("absence-note").value = "";
    document.getElementById("dialog-absence")?.showModal();
  }

  _openReidModal() {
    if (!this.selectedTrackId || !this.sceneData) return;
    document.getElementById("reid-modal-title").textContent = `Reconcile IDs · ${this.selectedTrackId}`;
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
    if (!sel.options.length) return showToast("No other tracks to compare in this scene.");
    document.getElementById("dialog-reid")?.showModal();
  }

  _openIssueModalWithPin(x, y) {
    this.pendingPin = x !== null && y !== null ? [Number(x.toFixed(2)), Number(y.toFixed(2))] : null;
    document.getElementById("issue-frame").max = String(this.sceneData.scene.frame_count - 1);
    document.getElementById("issue-frame").value = String(this.frameIndex);
    document.getElementById("issue-track").value = this.selectedTrackId || "";
    document.getElementById("issue-comment").value = "";
    const pinInfo = document.getElementById("issue-pin-info");
    if (this.pendingPin) {
      pinInfo.hidden = false;
      pinInfo.textContent = `Pinned on LiDAR · XY (${this.pendingPin[0]}, ${this.pendingPin[1]}) m`;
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
    document.getElementById("reason-input").required = action === "reopen" ||
      (action === "request_rework" && !this.sceneData?.issues?.some(issue => issue.status === "open"));
    document.getElementById("reason-submit").textContent = title;
    document.getElementById("dialog-reason")?.showModal();
  }

  _openTrackModal(op) {
    if (!this.selectedTrackId || !this.sceneData) return;
    this._trackModalOp = op;
    document.getElementById("track-modal-title").textContent =
      op === "split" ? `Split ${this.selectedTrackId} at F${this.frameIndex}` : `Merge into ${this.selectedTrackId}`;
    document.getElementById("track-modal-submit").textContent = op === "split" ? "Split track" : "Merge tracks";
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
      if (!sel.options.length) return showToast("No other tracks to merge in this scene.");
    }
    document.getElementById("dialog-track-modal")?.showModal();
  }

  async _openAuditDialog() {
    const scene = this.sceneToken;
    if (!scene) return;
    const request = this.auditRequest = Symbol();
    const dialog = document.getElementById("dialog-audit");
    auditRows.publish(null);
    dialog.showModal();
    const current = () => dialog.open && request === this.auditRequest && scene === this.sceneToken;
    try {
      const res = await api.listEvents(scene, 100);
      if (current()) auditRows.publish(res.events || []);
    } catch (err) {
      if (!current()) return;
      auditRows.publish([]);
      dialogFeedback(dialog, err.message || "Could not load history.", true);
    }
  }

  async _openExportDialog() {
    document.getElementById("dialog-export")?.showModal();
    await this._loadExportPreview();
  }

  async _loadExportPreview() {
    if (!this.sceneToken) return;
    const dialog = document.getElementById("dialog-export");
    const request = this.exportRequest = Symbol();
    const scene = this.sceneToken;
    const current = () => dialog.open && request === this.exportRequest && scene === this.sceneToken;
    this.lastExport = null;
    dialogFeedback(dialog);
    document.getElementById("btn-export-copy").disabled = true;
    document.getElementById("btn-export-download").disabled = true;
    document.getElementById("btn-export-release").hidden = true;
    document.getElementById("export-sha-label").textContent = "";
    const preview = document.getElementById("export-json-code");
    preview.textContent = "Loading preview…";
    try {
      const data = await api.exportScene(scene, this.exportFmt);
      if (!current()) return;
      this.lastExport = data;
      this._renderExportDialogPayload();
    } catch (err) {
      if (!current()) return;
      preview.textContent = "Select a format again to retry.";
      dialogFeedback(dialog, err.message || "Could not load export.", true);
    }
  }

  _renderExportDialogPayload() {
    if (!this.lastExport || !this.sceneData) return;
    document.getElementById("btn-export-copy").disabled = false;
    document.getElementById("btn-export-download").disabled = false;
    document.getElementById("export-sha-label").textContent = `SHA-256 ${this.lastExport.sha256.slice(0, 16)}`;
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
    const dialog = document.querySelector(".studio-dialog[open]");
    if (dialog) dialogFeedback(dialog, err?.message || "Action failed.", true);
    else showToast(err?.message || "Action failed.", "error");
  }
}
