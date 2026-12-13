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
        <span className="point-count" title="Số điểm LiDAR trong hộp">
          <span id="support"></span>
          <span className="point-unit"> LiDAR</span>
        </span>
        <button
          type="button"
          className="focus-track"
          title="Cận cảnh vật thể"
          aria-label="Cận cảnh vật thể đang chọn"
          onClick={() => document.getElementById("btn-focus-box")?.click()}
        >
          <AimOutlined />
        </button>
        <button
          id="btn-delete-box"
          type="button"
          title="Xóa hộp ở khung này (Delete)"
          aria-label="Xóa hộp ở khung này"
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
        <button type="button" id="btn-fit-points" className="btn btn-xs" title="Căn hộp theo điểm LiDAR">
          <ScanOutlined /> Căn theo điểm
        </button>
        <button type="button" id="btn-fit-ground" className="btn btn-xs">
          <VerticalAlignBottomOutlined /> Chạm đất
        </button>
        <button type="button" id="btn-track-occluded" className="btn btn-xs" title="Đổi trạng thái bị che (Q)">
          <EyeInvisibleOutlined /> Bị che <kbd>Q</kbd>
        </button>
        <button
          type="button"
          id="btn-track-outside"
          className="btn btn-xs"
          title="Đổi trạng thái ngoài cảnh (O)"
        >
          <ExportOutlined /> <span id="outside-label">Ngoài cảnh</span> <kbd>O</kbd>
        </button>
        <button type="button" id="btn-restore-box" className="btn btn-xs">
          Khôi phục hộp
        </button>
        <button type="button" id="btn-compare-fit" className="btn btn-xs" hidden>
          Xem trước khi căn
        </button>
      </div>
      <output id="fit-info" role="status"></output>
      <details onToggle={revealGroup} className="inspector-group motion-settings">
        <summary>
          <BranchesOutlined /> Nội suy và ngoại suy <span className="auto-state"></span>
        </summary>
        <label className="checkbox-row">
          <input id="toggle-auto-interp-active" type="checkbox" defaultChecked />
          <span>Tự nội suy giữa hai mốc</span>
        </label>
        <button id="btn-op-interp" type="button" className="btn btn-xs">
          Nội suy lại
        </button>
        <div className="scene-settings-block compact">
          <label className="field-row">
            <span>Đường nội suy</span>
            <select id="select-curve-mode-active" className="select-compact">
              <option value="auto">Tự động</option>
              <option value="linear">Linear</option>
              <option value="dynamic">Dynamic MA</option>
              <option value="c09_2a">C09 2A</option>
              <option value="c09_ma">C09 MA</option>
              <option value="c07_ma">C07 MA</option>
            </select>
          </label>
        </div>
        <details onToggle={revealGroup} id="manual-tail">
          <summary>Ngoại suy thủ công</summary>
          <div className="prop-row">
            <label htmlFor="prop-steps">Ngoại suy</label>
            <input
              id="prop-steps"
              type="number"
              min="1"
              max="20"
              defaultValue="2"
              className="input-compact prop-steps-input tabular"
              aria-label="Số khung ngoại suy"
            />
            <button id="btn-prop-back" type="button" className="btn btn-xs">
              Lùi (S)
            </button>
            <button id="btn-prop-fwd" type="button" className="btn btn-xs btn-primary">
              Tiến (W)
            </button>
          </div>
        </details>
        <label className="checkbox-row">
          <input id="enable-short-tail" type="checkbox" defaultChecked />
          Ngoại suy sau mốc (tối đa 4 khung / 2 giây)
        </label>
      </details>
    </div>
  );
}

export function Inspector() {
  return (
    <aside className="studio-right" aria-label="Chi tiết vật thể">
      <div className="empty-heading">Chi tiết vật thể</div>
      <ObjectHeading />
      <NextAction />
      <p id="tail-status" className="muted-text" hidden></p>
      <div id="inspector-empty" className="inspector-empty">
        <details onToggle={revealGroup} className="inspector-group">
          <summary>
            <SettingOutlined /> Cài đặt cảnh
          </summary>
          <div className="scene-settings-block">
            <label className="checkbox-row">
              <input id="toggle-auto-interp" type="checkbox" defaultChecked />
              <span>Tự nội suy giữa hai mốc</span>
            </label>
            <label className="field-row">
              <span>Đường nội suy</span>
              <select id="select-curve-mode" className="select-compact">
                <option value="auto">Tự động</option>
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
              <span>Lớp vật thể</span>
              <select id="insp-class" className="select-compact"></select>
            </label>
            <label className="field-stack">
              <span>Mức che khuất</span>
              <select id="insp-visibility" className="select-compact">
                <option value="full">Nhìn rõ</option>
                <option value="partial">Che một phần</option>
                <option value="heavy">Che nhiều</option>
                <option value="unknown">Chưa rõ</option>
                <option value="absent">Vắng mặt</option>
              </select>
            </label>
          </div>
          <label id="insp-custom-class-wrap" className="field-stack" hidden>
            <span>Tên lớp tùy chỉnh</span>
            <input
              id="insp-custom-class-input"
              type="text"
              className="input-compact"
              placeholder="custom.my_object"
            />
          </label>

          <div id="insp-visibility-warn" className="inline-warn" hidden>
            Kiểm tra mức che khuất trước khi duyệt.
          </div>

          <details onToggle={revealGroup} className="inspector-group geometry">
            <summary>
              <BorderOutlined /> Vị trí và kích thước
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
                <span>Rộng (m)</span>
                <input id="insp-w" type="number" step="0.001" min="0.05" max="40" className="input-compact" />
              </label>
              <label className="field-stack">
                <span>Dài (m)</span>
                <input id="insp-l" type="number" step="0.001" min="0.05" max="40" className="input-compact" />
              </label>
              <label className="field-stack">
                <span>Cao (m)</span>
                <input id="insp-h" type="number" step="0.001" min="0.05" max="40" className="input-compact" />
              </label>
            </div>

            <div className="field-grid-2 tabular">
              <label className="field-stack">
                <span>Góc xoay (°)</span>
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
          <SettingOutlined /> Thao tác nâng cao
        </summary>
        <button id="btn-end-track-here" className="btn btn-xs" type="button" hidden>
          Kết thúc sau khung này
        </button>
        <details onToggle={revealGroup} className="extra-tools">
          <summary>Công cụ cả cảnh</summary>
          <button id="btn-discover-intermediate" className="btn btn-xs">
            Tìm vật thể giữa các mốc
          </button>
          <button id="btn-accept-frame-prelabels" className="btn btn-xs" hidden>
            Duyệt gợi ý khung này
          </button>
          <button id="btn-accept-scene-prelabels" className="btn btn-xs" hidden>
            Duyệt gợi ý toàn cảnh
          </button>
        </details>
        <div id="insp-provenance-meta" className="provenance-strip tabular">
          <Provenance />
        </div>

        <div className="track-ops-section">
          <div className="section-label">Kiểm tra nhãn</div>
          <div className="ops-grid">
            <button id="btn-op-accept-segment" type="button" className="btn btn-xs btn-ok">
              Duyệt đoạn
            </button>
            <button id="btn-op-reject-box" type="button" className="btn btn-xs btn-danger">
              Từ chối hộp
            </button>
            <button id="btn-op-mark-absence" type="button" className="btn btn-xs">
              Đánh dấu vắng
            </button>
            <button id="btn-op-clear-absence" type="button" className="btn btn-xs">
              Bỏ dấu vắng
            </button>
            <button id="btn-op-resolve-reid" type="button" className="btn btn-xs">
              Ghép lại ID
            </button>
            <button id="btn-op-accept-track" type="button" className="btn btn-xs">
              Duyệt nhãn gợi ý
            </button>
          </div>

          <div className="section-label">Chỉnh quỹ đạo</div>
          <div className="ops-grid">
            <button id="btn-op-sync-size" type="button" className="btn btn-xs">
              Đồng bộ kích thước
            </button>

            <button id="btn-op-split" type="button" className="btn btn-xs">
              Tách tại đây
            </button>
            <button id="btn-op-merge" type="button" className="btn btn-xs">
              Gộp quỹ đạo
            </button>
            <button id="btn-op-trunc-after" type="button" className="btn btn-xs">
              Cắt phần sau
            </button>
            <button id="btn-op-trunc-before" type="button" className="btn btn-xs">
              Cắt phần trước
            </button>
            <button id="btn-op-delete-track" type="button" className="btn btn-xs btn-danger">
              Xóa cả quỹ đạo
            </button>
          </div>
        </div>
      </details>
    </aside>
  );
}
