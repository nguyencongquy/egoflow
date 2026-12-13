import { auditRows } from "./editorState";

function AuditList() {
  const rows = auditRows.useSnapshot();
  return (
    <ul id="audit-event-list" className="audit-list">
      {rows?.map((row, index) => (
        <li key={index} className="audit-row">
          <div>
            <strong>{row.action}</strong> · {row.summary}
          </div>
          <span className="muted-text tabular">
            rev {row.revision} · {row.actor} ({row.role})
          </span>
        </li>
      ))}
    </ul>
  );
}

export function EditorDialogs() {
  return (
    <>
      <AbsenceDialog />
      <ReidentifyDialog />
      <IssueDialog />
      <ReasonDialog />
      <TrackDialog />
      <ExportDialog />
      <AuditDialog />
      <ShortcutsDialog />
    </>
  );
}

function AbsenceDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-absence"
      className="modal"
    >
      <form id="form-absence" method="dialog" className="modal-body">
        <div className="modal-head">
          <h2 id="absence-modal-title">Mark Track Absence / Occlusion</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <div className="field-grid-2 tabular">
          <label className="field-stack">
            <span>Start frame</span>
            <input id="absence-start" type="number" min="0" className="input-compact" required />
          </label>
          <label className="field-stack">
            <span>End frame</span>
            <input id="absence-end" type="number" min="0" className="input-compact" required />
          </label>
        </div>
        <label className="field-stack">
          <span>Reason</span>
          <select id="absence-reason" className="select-compact">
            <option value="temporary_occlusion">Temporary occlusion</option>
            <option value="out_of_fov">Out of sensor range</option>
            <option value="exited_scene">Exited scene</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label className="field-stack">
          <span>Note (optional)</span>
          <input id="absence-note" type="text" className="input-compact" placeholder="Occluded behind truck" />
        </label>
        <div className="modal-actions">
          <button
            type="button"
            className="btn btn-sm"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Cancel
          </button>
          <button type="submit" className="btn btn-sm btn-primary">
            Mark Absent
          </button>
        </div>
      </form>
    </dialog>
  );
}

function ReidentifyDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-reid"
      className="modal"
    >
      <form id="form-reid" method="dialog" className="modal-body">
        <div className="modal-head">
          <h2 id="reid-modal-title">Resolve Ambiguous Re-ID</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <label className="field-stack">
          <span>Candidate track</span>
          <select id="reid-target-select" className="select-compact"></select>
        </label>
        <label className="field-stack">
          <span>Resolution action</span>
          <select id="reid-action-select" className="select-compact">
            <option value="merge">Merge tracks (same physical object)</option>
            <option value="keep_separate">Keep separate (distinct crossing objects)</option>
          </select>
        </label>
        <div className="modal-actions">
          <button
            type="button"
            className="btn btn-sm"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Cancel
          </button>
          <button type="submit" className="btn btn-sm btn-primary">
            Resolve Re-ID
          </button>
        </div>
      </form>
    </dialog>
  );
}

function IssueDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-issue"
      className="modal"
    >
      <form id="form-issue" method="dialog" className="modal-body">
        <div className="modal-head">
          <h2>Log QA Issue</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <div className="field-grid-2">
          <label className="field-stack">
            <span>Issue type</span>
            <select id="issue-type" className="select-compact">
              <option value="box_fit">Box fit</option>
              <option value="heading">Heading</option>
              <option value="class_error">Class error</option>
              <option value="missing_object">Missing object</option>
              <option value="false_positive">False positive</option>
              <option value="id_switch">ID switch</option>
              <option value="size_drift">Size drift</option>
              <option value="other">Other</option>
            </select>
          </label>
          <label className="field-stack">
            <span>Severity</span>
            <select id="issue-severity" className="select-compact">
              <option value="blocker">Blocker</option>
              <option value="minor">Minor</option>
            </select>
          </label>
        </div>
        <div className="field-grid-2">
          <label className="field-stack">
            <span>Frame</span>
            <input id="issue-frame" type="number" min="0" className="input-compact tabular" required />
          </label>
          <label className="field-stack">
            <span>Track ID (optional)</span>
            <input id="issue-track" type="text" className="input-compact" />
          </label>
        </div>
        <p id="issue-pin-info" className="muted-text tabular" hidden></p>
        <label className="field-stack">
          <span>Comment</span>
          <textarea
            id="issue-comment"
            rows={3}
            className="input-compact"
            placeholder="Describe what needs fixing"
            required
          ></textarea>
        </label>
        <div className="modal-actions">
          <button
            type="button"
            className="btn btn-sm"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Cancel
          </button>
          <button type="submit" className="btn btn-sm btn-primary">
            Create Issue
          </button>
        </div>
      </form>
    </dialog>
  );
}

function ReasonDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-reason"
      className="modal"
    >
      <form id="form-reason" method="dialog" className="modal-body">
        <div className="modal-head">
          <h2 id="reason-title">Confirm Action</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <label className="field-stack">
          <span id="reason-label">Reason</span>
          <textarea id="reason-input" rows={3} className="input-compact" placeholder="Enter reason"></textarea>
        </label>
        <div className="modal-actions">
          <button
            type="button"
            className="btn btn-sm"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Cancel
          </button>
          <button id="reason-submit" type="submit" className="btn btn-sm btn-primary">
            Confirm
          </button>
        </div>
      </form>
    </dialog>
  );
}

function TrackDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-track-modal"
      className="modal"
    >
      <form id="form-track-modal" method="dialog" className="modal-body">
        <div className="modal-head">
          <h2 id="track-modal-title">Track Operation</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <label id="track-modal-split-wrap" className="field-stack" hidden>
          <span>New Track ID (optional)</span>
          <input
            id="track-modal-new-id"
            type="text"
            className="input-compact"
            placeholder="Leave blank to auto-assign"
          />
        </label>
        <label id="track-modal-merge-wrap" className="field-stack" hidden>
          <span>Merge with target track</span>
          <select id="track-modal-merge-select" className="select-compact"></select>
        </label>
        <div className="modal-actions">
          <button
            type="button"
            className="btn btn-sm"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Cancel
          </button>
          <button type="submit" className="btn btn-sm btn-primary">
            Apply
          </button>
        </div>
      </form>
    </dialog>
  );
}

function ExportDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-export"
      className="modal modal-lg"
    >
      <div className="modal-body">
        <div className="modal-head">
          <h2>Export Scene Annotations</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <div className="export-controls">
          <div className="segmented" role="group" aria-label="Export format">
            <button type="button" className="seg-btn is-active" data-export-fmt="standard">
              Standard JSON
            </button>
            <button type="button" className="seg-btn" data-export-fmt="nuscenes">
              nuScenes Compat
            </button>
            <button type="button" className="seg-btn" data-export-fmt="audit">
              Audit Log
            </button>
          </div>
          <span id="export-sha-label" className="muted-text tabular"></span>
        </div>
        <pre className="json-preview">
          <code id="export-json-code"></code>
        </pre>
        <div className="modal-actions">
          <button id="btn-export-copy" type="button" className="btn btn-sm">
            Copy JSON
          </button>
          <button id="btn-export-download" type="button" className="btn btn-sm">
            Download JSON
          </button>
          <button id="btn-export-release" type="button" className="btn btn-sm btn-primary" hidden>
            Release Official Export
          </button>
        </div>
      </div>
    </dialog>
  );
}

function AuditDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-audit"
      className="modal modal-lg"
    >
      <div className="modal-body">
        <div className="modal-head">
          <h2>Scene Event History</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Close
          </button>
        </div>
        <AuditList />
      </div>
    </dialog>
  );
}

function ShortcutsDialog() {
  return (
    <dialog
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      id="dialog-shortcuts"
      className="modal"
    >
      <div className="modal-body">
        <div className="modal-head">
          <h2>Phím tắt</h2>
          <button
            type="button"
            className="btn btn-xs btn-ghost"
            onClick={(event) => event.currentTarget.closest("dialog")?.close()}
            data-close-dialog
          >
            Đóng
          </button>
        </div>
        <table className="shortcuts-table">
          <tbody>
            <tr>
              <td>
                <code>A</code> / <code>D</code> hoặc <code>&larr;</code> / <code>&rarr;</code>
              </td>
              <td>Khung trước / sau</td>
            </tr>
            <tr>
              <td>
                <code>[</code> / <code>]</code>
              </td>
              <td>Mốc trước / sau của vật thể</td>
            </tr>
            <tr>
              <td>
                <code>K</code>
              </td>
              <td>Đặt mốc ở khung hiện tại</td>
            </tr>
            <tr>
              <td>
                <code>Q</code> / <code>O</code>
              </td>
              <td>Bị che / Ngoài cảnh</td>
            </tr>
            <tr>
              <td>
                <code>Space</code>
              </td>
              <td>Phát / Tạm dừng</td>
            </tr>
            <tr>
              <td>
                <code>V</code> / <code>N</code> / <code>I</code>
              </td>
              <td>Chọn / Vẽ hộp 3D / Ghim lỗi</td>
            </tr>
            <tr>
              <td>
                <code>W</code> / <code>S</code>
              </td>
              <td>Ngoại suy tiến / lùi</td>
            </tr>
            <tr>
              <td>
                <code>R</code> / Nhấp đúp
              </td>
              <td>Đặt lại / Cận cảnh</td>
            </tr>
            <tr>
              <td>
                <code>Ctrl/Cmd + Z</code>
              </td>
              <td>Hoàn tác thay đổi gần nhất</td>
            </tr>
            <tr>
              <td>
                <code>Xóa</code> / <code>Backspace</code>
              </td>
              <td>Xóa hộp ở khung hiện tại</td>
            </tr>
          </tbody>
        </table>
      </div>
    </dialog>
  );
}
