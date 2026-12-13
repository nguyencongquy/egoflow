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
          <button type="button" className="btn" data-close-dialog>Hủy</button>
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
        <button type="button" className="popup-close" aria-label="Đóng" title="Đóng (Esc)" data-close-dialog>
          <CloseOutlined />
        </button>
      </header>
      {form ? <form id={form} method="dialog">{content}</form> : content}
    </dialog>
  );
}

const actionNames: Record<string, string> = {
  ingest: "Nhập cảnh", import_prelabels: "Nhập nhãn gợi ý", workflow_claim: "Nhận cảnh",
  workflow_unclaim: "Trả cảnh", workflow_submit_qa: "Gửi kiểm tra", workflow_approve: "Duyệt cảnh",
  workflow_request_rework: "Yêu cầu sửa", workflow_reopen: "Mở lại cảnh", upsert_keyframe: "Lưu mốc",
  delete_box: "Xóa hộp", confirm_keyframe: "Đặt mốc", create_issue: "Báo lỗi", undo: "Hoàn tác",
};
const roles: Record<string, string> = {
  admin: "Quản trị", reviewer: "Kiểm tra", labeler: "Gán nhãn", system: "Hệ thống",
};

function AuditList() {
  const rows = auditRows.useSnapshot();
  return (
    <ul id="audit-event-list" className="audit-list">
      {!rows?.length && <li className="muted-text">{rows ? "Chưa có thao tác nào trong cảnh này." : "Đang tải lịch sử…"}</li>}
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
  ["Điều hướng", [
    ["Khung trước", "A", "←"], ["Khung sau", "D", "→"], ["Mốc trước / sau", "[", "]"],
    ["Phát / Tạm dừng", "Space"],
    ["Về toàn cảnh", "R"], ["Cận cảnh vật thể", "Nhấp đúp"],
  ]],
  ["Gán nhãn", [
    ["Chọn vật thể", "V"], ["Vẽ hộp", "N"], ["Ghim lỗi", "I"], ["Đặt mốc", "K"],
    ["Bị che / Ngoài cảnh", "Q", "O"], ["Ngoại suy tiến / lùi", "W", "S"],
    ["Hoàn tác", "Ctrl / ⌘ + Z"], ["Xóa hộp tại khung này", "Delete", "Backspace"],
  ]],
  ["Chỉnh hộp trên mặt chiếu", [
    ["Chỉnh chậm", "Alt + kéo"], ["Xoay hộp", "Shift + kéo ngang"], ["Hủy thao tác", "Esc"],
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
    <Dialog name="issue" title="Báo lỗi gán nhãn" form="form-issue" action="Tạo báo lỗi">
      <div className="field-grid-2">
        <label className="field-stack">Loại lỗi
          <select id="issue-type">
            <option value="box_fit">Hộp chưa khớp</option>
            <option value="heading">Sai hướng</option>
            <option value="class_error">Sai lớp</option>
            <option value="missing_object">Thiếu vật thể</option>
            <option value="false_positive">Vật thể thừa</option>
            <option value="id_switch">Nhầm ID</option>
            <option value="size_drift">Lệch kích thước</option>
            <option value="other">Khác</option>
          </select>
        </label>
        <label className="field-stack">Mức độ
          <select id="issue-severity">
            <option value="blocker">Chặn duyệt</option>
            <option value="minor">Nhẹ</option>
          </select>
        </label>
        <label className="field-stack">Khung hình
          <input id="issue-frame" type="number" min="0" required />
        </label>
        <label className="field-stack">ID vật thể (tùy chọn)
          <input id="issue-track" type="text" placeholder="Ví dụ: car-slot-02" />
        </label>
      </div>
      <p id="issue-pin-info" className="dialog-note" hidden />
      <label className="field-stack">Mô tả lỗi
        <textarea id="issue-comment" rows={3} placeholder="Mô tả vị trí và phần cần chỉnh sửa" required />
      </label>
    </Dialog>
  );
}

function ExportDialog() {
  return (
    <Dialog name="export" title="Xuất nhãn của cảnh">
      <div className="export-controls">
        <div role="group" aria-label="Định dạng xuất">
          <button type="button" aria-pressed="true" data-export-fmt="standard">JSON chuẩn</button>
          <button type="button" aria-pressed="false" data-export-fmt="nuscenes">nuScenes</button>
          <button type="button" aria-pressed="false" data-export-fmt="audit">Nhật ký</button>
        </div>
        <span id="export-sha-label" className="muted-text tabular" />
      </div>
      <pre className="json-preview" tabIndex={0} aria-label="Xem trước JSON"><code id="export-json-code" /></pre>
      <div className="export-actions">
        <button id="btn-export-copy" type="button" className="btn" disabled>
          <CopyOutlined /> Sao chép
        </button>
        <button id="btn-export-download" type="button" className="btn btn-primary" disabled>
          <DownloadOutlined /> Tải JSON
        </button>
        <button id="btn-export-release" type="button" className="btn" hidden>Phát hành chính thức</button>
      </div>
    </Dialog>
  );
}

export function EditorDialogs() {
  return (
    <>
      <Dialog name="absence" title="Đánh dấu vắng" titleId="absence-modal-title"
        form="form-absence" action="Đánh dấu vắng">
        <div className="field-grid-2">
          <label className="field-stack">Khung bắt đầu
            <input id="absence-start" type="number" min="0" required />
          </label>
          <label className="field-stack">Khung kết thúc
            <input id="absence-end" type="number" min="0" required />
          </label>
        </div>
        <label className="field-stack">Lý do
          <select id="absence-reason">
            <option value="temporary_occlusion">Bị che tạm thời</option>
            <option value="out_of_fov">Ngoài vùng cảm biến</option>
            <option value="exited_scene">Đã rời cảnh</option>
            <option value="other">Khác</option>
          </select>
        </label>
        <label className="field-stack">Ghi chú (tùy chọn)
          <input id="absence-note" type="text" placeholder="Ví dụ: bị xe tải che khuất" />
        </label>
      </Dialog>
      <Dialog name="reid" title="Ghép lại ID" titleId="reid-modal-title" form="form-reid" action="Áp dụng">
        <label className="field-stack">Quỹ đạo đối chiếu
          <select id="reid-target-select" required />
        </label>
        <label className="field-stack">Cách xử lý
          <select id="reid-action-select">
            <option value="merge">Gộp quỹ đạo của cùng vật thể</option>
            <option value="keep_separate">Giữ riêng hai vật thể khác nhau</option>
          </select>
        </label>
      </Dialog>
      <IssueDialog />
      <Dialog name="reason" title="Xác nhận thay đổi" form="form-reason" action="Xác nhận">
        <label className="field-stack"><span id="reason-label">Lý do</span>
          <textarea id="reason-input" rows={3} placeholder="Nhập lý do" />
        </label>
      </Dialog>
      <Dialog name="track-modal" title="Chỉnh quỹ đạo" form="form-track-modal" action="Áp dụng">
        <label id="track-modal-split-wrap" className="field-stack" hidden>ID quỹ đạo mới (tùy chọn)
          <input id="track-modal-new-id" type="text" placeholder="Để trống để tạo ID tự động" />
        </label>
        <label id="track-modal-merge-wrap" className="field-stack" hidden>Quỹ đạo cần gộp
          <select id="track-modal-merge-select" />
        </label>
      </Dialog>
      <ExportDialog />
      <Dialog name="audit" title="Lịch sử thao tác"><AuditList /></Dialog>
      <Dialog name="shortcuts" title="Phím tắt"><ShortcutList /></Dialog>
      <Dialog name="confirm" title="Xác nhận">
        <p id="confirm-message" />
        <footer className="modal-actions">
          <button type="button" className="btn" data-close-dialog>Hủy</button>
          <button id="confirm-accept" type="button" className="btn btn-primary"
            onClick={e => e.currentTarget.closest("dialog")?.close("accept")} />
        </footer>
      </Dialog>
    </>
  );
}
