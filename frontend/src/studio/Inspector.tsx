import {
  AimOutlined,
  BorderOutlined,
  BranchesOutlined,
  DeleteOutlined,
  EyeInvisibleOutlined,
  ScanOutlined,
  SettingOutlined,
  VerticalAlignBottomOutlined,
  ExportOutlined,
} from "@ant-design/icons";
import { InspectorBadges, Provenance, SceneMetrics } from "./StatusBadges";
import { ResearchControls } from "./ResearchControls";

import { guidance } from "./editorState";

function NextAction() {
  const guide = guidance.useSnapshot();
  return (
    <p id="next-action" role="status">
      {guide?.text}
      {guide?.action && (
        <>
          {" "}
          <button type="button" onClick={guide.action.run}>
            {guide.action.label}
          </button>
        </>
      )}
    </p>
  );
}

function ObjectHeading() {
  return (
    <div className="object-heading">
      <div className="identity-line">
        <strong id="insp-track-id" className="tabular"></strong>
        <span className="point-count" title="LiDAR points in box">
          <span id="support"></span>
          <span className="point-unit"> in box</span>
        </span>
        <button
          type="button"
          className="focus-track"
          title="Focus on object"
          aria-label="Focus on selected object"
          onClick={() => document.getElementById("btn-focus-box")?.click()}
        >
          <AimOutlined />
        </button>
        <button
          id="btn-delete-box"
          type="button"
          title="Delete box in this frame (Delete)"
          aria-label="Delete current box"
        >
          <DeleteOutlined />
        </button>
      </div>
      <div className="identity-meta">
        <span id="insp-source-tag"></span>
        <div id="insp-badges" className="badge-row">
          <InspectorBadges />
        </div>
      </div>
    </div>
  );
}

function revealGroup(event: React.SyntheticEvent<HTMLDetailsElement>) {
  const group = event.currentTarget;
  if (!group.open) return;
  const panel = group.closest(".studio-right");
  if (!panel) return;
  const bounds = panel.getBoundingClientRect();
  const area = group.getBoundingClientRect();
  const overflow = area.bottom - bounds.bottom + 8;
  if (overflow > 0) {
    // Scroll to the start of a row so the sticky name never covers half a label.
    const headerHeight = panel.querySelector(".identity-line")?.clientHeight ?? 0;
    const top = bounds.top + headerHeight + 12;
    const rows = panel.querySelectorAll("#next-action,.box-attributes,.quick-actions,.inspector-group");
    const firstVisible = Array.from(rows)
      .map(row => row.getBoundingClientRect().top)
      .find(y => y >= top + overflow && y <= area.top);
    panel.scrollTop += Math.max(0, (firstVisible ?? area.top) - top);
  }
}

function BoxActions() {
  return (
    <div id="track-quick" hidden>
      <div className="quick-actions">
        <button type="button" id="btn-fit-points" className="btn btn-xs" title="Fit box to LiDAR points">
          <ScanOutlined /> Fit to points
        </button>
        <button type="button" id="btn-fit-ground" className="btn btn-xs">
          <VerticalAlignBottomOutlined /> Snap to ground
        </button>
        <button type="button" id="btn-track-occluded" className="btn btn-xs" title="Toggle occlusion (Q)">
          <EyeInvisibleOutlined /> Occluded <kbd>Q</kbd>
        </button>
        <button
          type="button"
          id="btn-track-outside"
          className="btn btn-xs"
          title="Toggle outside status (O)"
        >
          <ExportOutlined /> <span id="outside-label">Outside</span> <kbd>O</kbd>
        </button>
        <button type="button" id="btn-restore-box" className="btn btn-xs">
          Restore box
        </button>
        <button type="button" id="btn-compare-fit" className="btn btn-xs" hidden>
          Preview fit
        </button>
      </div>
      <output id="fit-info" role="status"></output>
      <details onToggle={revealGroup} className="inspector-group motion-settings">
        <summary>
          <BranchesOutlined /> Interpolation and prediction <span className="auto-state"></span>
        </summary>
        <label className="checkbox-row">
          <input id="toggle-auto-interp-active" type="checkbox" defaultChecked />
          <span>Auto-interpolate between anchors</span>
        </label>
        <button id="btn-op-interp" type="button" className="btn btn-xs">
          Recompute
        </button>
        <div className="scene-settings-block compact">
          <label className="field-row">
            <span>Interpolation method</span>
            <select id="select-curve-mode-active" className="select-compact">
              <option value="auto">Auto</option>
              <option value="linear">Linear</option>
              <option value="dynamic">Dynamic MA</option>
              <option value="c09_2a">C09 2A</option>
              <option value="c09_ma">C09 MA</option>
              <option value="c07_ma">C07 MA</option>
            </select>
          </label>
        </div>
        <details onToggle={revealGroup} id="manual-tail">
          <summary>Manual extrapolation</summary>
          <div className="prop-row">
            <label htmlFor="prop-steps">Extrapolate</label>
            <input
              id="prop-steps"
              type="number"
              min="1"
              max="20"
              defaultValue="2"
              className="input-compact prop-steps-input tabular"
              aria-label="Frames to predict"
            />
            <button id="btn-prop-back" type="button" className="btn btn-xs">
              Back (S)
            </button>
            <button id="btn-prop-fwd" type="button" className="btn btn-xs btn-primary">
              Forward (W)
            </button>
          </div>
        </details>
        <label className="checkbox-row">
          <input id="enable-short-tail" type="checkbox" defaultChecked />
          Predict after anchor (up to 4 frames / 2 s)
        </label>
      </details>
    </div>
  );
}

export function Inspector() {
  return (
    <aside className="studio-right" aria-label="Object details">
      <div className="empty-heading">Object details</div>
      <ObjectHeading />
      <NextAction />
      <p id="tail-status" className="muted-text" hidden></p>
      <div id="inspector-empty" className="inspector-empty">
        <details onToggle={revealGroup} className="inspector-group">
          <summary>
            <SettingOutlined /> Scene settings
          </summary>
          <div className="scene-settings-block">
            <label className="checkbox-row">
              <input id="toggle-auto-interp" type="checkbox" defaultChecked />
              <span>Auto-interpolate between anchors</span>
            </label>
            <label className="field-row">
              <span>Interpolation method</span>
              <select id="select-curve-mode" className="select-compact">
                <option value="auto">Auto</option>
                <option value="linear">Linear + SLERP</option>
                <option value="dynamic">Dynamic Multi-Anchor</option>
                <option value="c09_2a">C09 GBDT 2-Anchor</option>
                <option value="c09_ma">C09 GBDT Multi-Anchor</option>
                <option value="c07_ma">C07 Kinematic Multi-Anchor</option>
              </select>
            </label>
            <div className="scene-metrics-list tabular" id="inspector-scene-metrics">
              <SceneMetrics />
            </div>
          </div>
        </details>
      </div>

      <div id="inspector-active" className="inspector-active" hidden>
        <form id="inspector-form" className="inspector-form" noValidate>
          <div className="box-attributes">
            <label className="field-stack">
              <span>Object class</span>
              <select id="insp-class" className="select-compact"></select>
            </label>
            <label className="field-stack">
              <span>Visibility</span>
              <select id="insp-visibility" className="select-compact">
                <option value="full">Visible</option>
                <option value="partial">Partly occluded</option>
                <option value="heavy">Heavily occluded</option>
                <option value="unknown">Unknown</option>
                <option value="absent">Absent</option>
              </select>
            </label>
          </div>
          <label id="insp-custom-class-wrap" className="field-stack" hidden>
            <span>Custom class name</span>
            <input
              id="insp-custom-class-input"
              type="text"
              className="input-compact"
              placeholder="custom.my_object"
            />
          </label>

          <div id="insp-visibility-warn" className="inline-warn" hidden>
            Check occlusion before approval.
          </div>

          <details onToggle={revealGroup} className="inspector-group geometry">
            <summary>
              <BorderOutlined /> Position and dimensions
            </summary>
            <div className="field-grid-3 tabular">
              <label className="field-stack">
                <span>X (m)</span>
                <input id="insp-x" type="number" step="0.001" className="input-compact" />
              </label>
              <label className="field-stack">
                <span>Y (m)</span>
                <input id="insp-y" type="number" step="0.001" className="input-compact" />
              </label>
              <label className="field-stack">
                <span>Z (m)</span>
                <input id="insp-z" type="number" step="0.001" className="input-compact" />
              </label>
            </div>

            <div className="field-grid-3 tabular">
              <label className="field-stack">
                <span>Width (m)</span>
                <input id="insp-w" type="number" step="0.001" min="0.05" max="40" className="input-compact" />
              </label>
              <label className="field-stack">
                <span>Length (m)</span>
                <input id="insp-l" type="number" step="0.001" min="0.05" max="40" className="input-compact" />
              </label>
              <label className="field-stack">
                <span>Height (m)</span>
                <input id="insp-h" type="number" step="0.001" min="0.05" max="40" className="input-compact" />
              </label>
            </div>

            <div className="field-grid-2 tabular">
              <label className="field-stack">
                <span>Yaw (°)</span>
                <input id="insp-yaw" type="number" step="0.1" className="input-compact" />
              </label>
            </div>
          </details>
        </form>
      </div>
      <BoxActions />
      <ResearchControls />
      <details onToggle={revealGroup} id="track-more" className="inspector-group" hidden>
        <summary>
          <SettingOutlined /> Advanced actions
        </summary>
        <button id="btn-end-track-here" className="btn btn-xs" type="button" hidden>
          End after this frame
        </button>
        <details onToggle={revealGroup} className="extra-tools">
          <summary>Scene tools</summary>
          <button id="btn-discover-intermediate" className="btn btn-xs">
            Find objects between anchors
          </button>
          <button id="btn-accept-frame-prelabels" className="btn btn-xs" hidden>
            Approve frame proposals
          </button>
          <button id="btn-accept-scene-prelabels" className="btn btn-xs" hidden>
            Approve scene proposals
          </button>
        </details>
        <div id="insp-provenance-meta" className="provenance-strip tabular">
          <Provenance />
        </div>

        <div className="track-ops-section">
          <div className="section-label">Review labels</div>
          <div className="ops-grid">
            <button id="btn-op-accept-segment" type="button" className="btn btn-xs btn-ok">
              Approve segment
            </button>
            <button id="btn-op-reject-box" type="button" className="btn btn-xs btn-danger">
              Reject box
            </button>
            <button id="btn-op-mark-absence" type="button" className="btn btn-xs">
              Mark absent
            </button>
            <button id="btn-op-clear-absence" type="button" className="btn btn-xs">
              Clear absence
            </button>
            <button id="btn-op-resolve-reid" type="button" className="btn btn-xs">
              Reconcile IDs
            </button>
            <button id="btn-op-accept-track" type="button" className="btn btn-xs">
              Review proposals
            </button>
          </div>

          <div className="section-label">Edit track</div>
          <div className="ops-grid">
            <button id="btn-op-sync-size" type="button" className="btn btn-xs">
              Sync dimensions
            </button>

            <button id="btn-op-split" type="button" className="btn btn-xs">
              Split here
            </button>
            <button id="btn-op-merge" type="button" className="btn btn-xs">
              Merge tracks
            </button>
            <button id="btn-op-trunc-after" type="button" className="btn btn-xs">
              Trim after
            </button>
            <button id="btn-op-trunc-before" type="button" className="btn btn-xs">
              Trim before
            </button>
            <button id="btn-op-delete-track" type="button" className="btn btn-xs btn-danger">
              Delete track
            </button>
          </div>
        </div>
      </details>
    </aside>
  );
}
