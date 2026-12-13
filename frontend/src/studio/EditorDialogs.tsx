import type { ReactNode } from "react";
import {
  BranchesOutlined, CheckCircleOutlined, CloseOutlined, CopyOutlined, DownloadOutlined,
  ExportOutlined, EyeInvisibleOutlined, FlagOutlined, HistoryOutlined, LinkOutlined,
  QuestionCircleOutlined, WarningOutlined,
} from "@ant-design/icons";
import { auditRows } from "./editorState";

const icons = {
  absence: <EyeInvisibleOutlined />, reid: <LinkOutlined />, issue: <FlagOutlined />,
  reason: <CheckCircleOutlined />, "track-modal": <BranchesOutlined />, export: <ExportOutlined />,
  audit: <HistoryOutlined />, shortcuts: <QuestionCircleOutlined />, confirm: <WarningOutlined />,
};

function Dialog({ name, title, titleId = name + "-title", children, form, action }: {
  name: keyof typeof icons;
  title: string;
  titleId?: string;
  children: ReactNode;
  form?: string;
  action?: string;
}) {
  const content = (
    <>
      <div className="dialog-content">{children}</div>
      <div className="dialog-feedback" role="status" hidden />
      {action && (
        <footer className="modal-actions">
          <button type="button" className="btn" data-close-dialog>Cancel</button>
          <button id={name + "-submit"} type="submit" className="btn btn-primary">{action}</button>
        </footer>
      )}
    </>
  );
  return (
    <dialog
      id={"dialog-" + name}
      className="modal studio-dialog"
      aria-labelledby={titleId}
      onClick={event => {
        const target = event.target as HTMLElement;
        if (target === event.currentTarget || target.closest("[data-close-dialog]"))
          event.currentTarget.close();
      }}
    >
      <header className="modal-head">
        <span className="dialog-icon">{icons[name]}</span>
        <h2 id={titleId}>{title}</h2>
        <button type="button" className="popup-close" aria-label="Close" title="Close (Esc)" data-close-dialog>
          <CloseOutlined />
        </button>
      </header>
      {form ? <form id={form} method="dialog">{content}</form> : content}
    </dialog>
  );
}

const actionNames: Record<string, string> = {
  ingest: "Import scene", import_prelabels: "Import proposals", workflow_claim: "Claim scene",
  workflow_unclaim: "Release scene", workflow_submit_qa: "Submit for review", workflow_approve: "Approve scene",
  workflow_request_rework: "Request changes", workflow_reopen: "Reopen scene", upsert_keyframe: "Save anchor",
  delete_box: "Delete box", confirm_keyframe: "Set anchor", create_issue: "Report issue", undo: "Undo",
};
const roles: Record<string, string> = {
  admin: "Admin", reviewer: "Review", labeler: "Annotate", system: "System",
};

function AuditList() {
  const rows = auditRows.useSnapshot();
  return (
    <ul id="audit-event-list" className="audit-list">
      {!rows?.length && <li className="muted-text">{rows ? "No actions in this scene yet." : "Loading history…"}</li>}
      {rows?.map((row, i) => (
        <li key={row.revision + "-" + i} className="audit-row">
          <span className="revision">#{row.revision}</span>
          <div>
            <strong title={row.action}>{actionNames[row.action] ?? row.action.replaceAll("_", " ")}</strong>
            <p>{row.summary}</p>
          </div>
          <div className="audit-author">
            {row.actor}<p>{roles[row.role] ?? row.role}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

const shortcuts = [
  ["Navigation", [
    ["Previous frame", "A", "←"], ["Next frame", "D", "→"], ["Previous / next anchor", "[", "]"],
    ["Play / Pause", "Space"],
    ["Reset view", "R"], ["Focus on object", "Double-click"],
  ]],
  ["Annotate", [
    ["Select object", "V"], ["Draw box", "N"], ["Pin issue", "I"], ["Set anchor", "K"],
    ["Occluded / Outside", "Q", "O"], ["Predict forward / backward", "W", "S"],
    ["Undo", "Ctrl / ⌘ + Z"], ["Delete box in this frame", "Delete", "Backspace"],
  ]],
  ["Edit box in orthographic view", [
    ["Fine adjustment", "Alt + drag"], ["Rotate box", "Shift + drag horizontally"], ["Cancel action", "Esc"],
  ]],
] as const;

function ShortcutList() {
  return shortcuts.map(([title, items]) => (
    <section key={title} className="shortcut-group">
      <h3>{title}</h3>
      {items.map(([label, ...keys]) => (
        <div key={label}><span>{label}</span>{keys.map(key => <kbd key={key}>{key}</kbd>)}</div>
      ))}
    </section>
  ));
}

function IssueDialog() {
  return (
    <Dialog name="issue" title="Report annotation issue" form="form-issue" action="Create issue">
      <div className="field-grid-2">
        <label className="field-stack">Issue type
          <select id="issue-type">
            <option value="box_fit">Poor fit</option>
            <option value="heading">Wrong heading</option>
            <option value="class_error">Wrong class</option>
            <option value="missing_object">Missing object</option>
            <option value="false_positive">Extra object</option>
            <option value="id_switch">ID switch</option>
            <option value="size_drift">Incorrect size</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label className="field-stack">Severity
          <select id="issue-severity">
            <option value="blocker">Blocking</option>
            <option value="minor">Minor</option>
          </select>
        </label>
        <label className="field-stack">Frame
          <input id="issue-frame" type="number" min="0" required />
        </label>
        <label className="field-stack">Object ID (optional)
          <input id="issue-track" type="text" placeholder="Example: car-slot-02" />
        </label>
      </div>
      <p id="issue-pin-info" className="dialog-note" hidden />
      <label className="field-stack">Issue description
        <textarea id="issue-comment" rows={3} placeholder="Describe the location and required correction" required />
      </label>
    </Dialog>
  );
}

function ExportDialog() {
  return (
    <Dialog name="export" title="Export scene annotations">
      <div className="export-controls">
        <div role="group" aria-label="Export format">
          <button type="button" aria-pressed="true" data-export-fmt="standard">Standard JSON</button>
          <button type="button" aria-pressed="false" data-export-fmt="nuscenes">nuScenes</button>
          <button type="button" aria-pressed="false" data-export-fmt="audit">Activity log</button>
        </div>
        <span id="export-sha-label" className="muted-text tabular" />
      </div>
      <pre className="json-preview" tabIndex={0} aria-label="Preview JSON"><code id="export-json-code" /></pre>
      <div className="export-actions">
        <button id="btn-export-copy" type="button" className="btn" disabled>
          <CopyOutlined /> Copy
        </button>
        <button id="btn-export-download" type="button" className="btn btn-primary" disabled>
          <DownloadOutlined /> Download JSON
        </button>
        <button id="btn-export-release" type="button" className="btn" hidden>Publish final labels</button>
      </div>
    </Dialog>
  );
}

export function EditorDialogs() {
  return (
    <>
      <Dialog name="absence" title="Mark absent" titleId="absence-modal-title"
        form="form-absence" action="Mark absent">
        <div className="field-grid-2">
          <label className="field-stack">Start frame
            <input id="absence-start" type="number" min="0" required />
          </label>
          <label className="field-stack">End frame
            <input id="absence-end" type="number" min="0" required />
          </label>
        </div>
        <label className="field-stack">Reason
          <select id="absence-reason">
            <option value="temporary_occlusion">Temporary occlusion</option>
            <option value="out_of_fov">Outside sensor range</option>
            <option value="exited_scene">Left the scene</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label className="field-stack">Note (optional)
          <input id="absence-note" type="text" placeholder="Example: hidden behind a truck" />
        </label>
      </Dialog>
      <Dialog name="reid" title="Reconcile IDs" titleId="reid-modal-title" form="form-reid" action="Apply">
        <label className="field-stack">Reference track
          <select id="reid-target-select" required />
        </label>
        <label className="field-stack">Action
          <select id="reid-action-select">
            <option value="merge">Merge tracks for the same object</option>
            <option value="keep_separate">Keep distinct objects separate</option>
          </select>
        </label>
      </Dialog>
      <IssueDialog />
      <Dialog name="reason" title="Confirm changes" form="form-reason" action="Confirm">
        <label className="field-stack"><span id="reason-label">Reason</span>
          <textarea id="reason-input" rows={3} placeholder="Enter a reason" />
        </label>
      </Dialog>
      <Dialog name="track-modal" title="Edit track" form="form-track-modal" action="Apply">
        <label id="track-modal-split-wrap" className="field-stack" hidden>New track ID (optional)
          <input id="track-modal-new-id" type="text" placeholder="Leave blank to generate an ID" />
        </label>
        <label id="track-modal-merge-wrap" className="field-stack" hidden>Track to merge
          <select id="track-modal-merge-select" />
        </label>
      </Dialog>
      <ExportDialog />
      <Dialog name="audit" title="Activity history"><AuditList /></Dialog>
      <Dialog name="shortcuts" title="Keyboard shortcuts"><ShortcutList /></Dialog>
      <Dialog name="confirm" title="Confirm">
        <p id="confirm-message" />
        <footer className="modal-actions">
          <button type="button" className="btn" data-close-dialog>Cancel</button>
          <button id="confirm-accept" type="button" className="btn btn-primary"
            onClick={e => e.currentTarget.closest("dialog")?.close("accept")} />
        </footer>
      </Dialog>
    </>
  );
}
