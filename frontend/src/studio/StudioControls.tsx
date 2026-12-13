import { useState } from "react";
import { Tooltip } from "antd";
import {
  AimOutlined, AppstoreOutlined, BorderOutlined, DoubleLeftOutlined, DoubleRightOutlined,
  ExportOutlined, FlagOutlined, LeftOutlined, MenuFoldOutlined, MenuUnfoldOutlined,
  QuestionCircleOutlined, RightOutlined, RollbackOutlined, SelectOutlined, SettingOutlined,
} from "@ant-design/icons";
import { timeline, trackRows } from "./editorState";

const tools = [
  { key: "select", name: "Chọn", hint: "Chọn vật thể (V)", Icon: SelectOutlined },
  { key: "draw", name: "Vẽ hộp", hint: "Vẽ hộp mới (N)", Icon: BorderOutlined },
  { key: "pin", name: "Ghim lỗi", hint: "Ghim lỗi QC (I)", Icon: FlagOutlined },
];

export function Toolbar() {
  function resetLayout() {
    document.querySelector<HTMLElement>(".studio-workspace")?.style.removeProperty("--right");
    dispatchEvent(new Event("egoflow-reset-layout"));
  }
  return (
    <aside id="workspace-toolbar" aria-label="Công cụ gán nhãn">
      <div role="group" aria-label="Chế độ con trỏ">
        {tools.map(({ key, name, hint, Icon }) => (
          <Tooltip key={key} title={hint} placement="right">
            <button type="button" id={"btn-tool-" + key} data-tool={key}
              aria-label={hint} aria-pressed={key === "select"}>
              <Icon /> {name}
            </button>
          </Tooltip>
        ))}
      </div>
      <div role="group" aria-label="Chỉnh sửa">
        <button type="button" id="btn-focus-box" disabled title="Cận cảnh vật thể">
          <AimOutlined /> Cận cảnh
        </button>
        <button type="button" id="btn-undo" disabled title="Hoàn tác (Ctrl/Cmd+Z)">
          <RollbackOutlined /> Hoàn tác
        </button>
      </div>
      <div role="group" aria-label="Không gian làm việc">
        <button type="button" onClick={resetLayout} title="Đặt lại bố cục và kích thước các vùng">
          <AppstoreOutlined /> Đặt lại
        </button>
        <button type="button" title="Xem phím tắt"
          onClick={() => document.querySelector<HTMLDialogElement>("#dialog-shortcuts")?.showModal()}>
          <QuestionCircleOutlined /> Phím tắt
        </button>
      </div>
    </aside>
  );
}

export function HeaderActions() {
  const [collapsed, setCollapsed] = useState(false);
  const toggle = collapsed ? "Hiện thanh bên" : "Thu gọn thanh bên";
  return (
    <div id="workspace-header-actions">
      <button type="button" aria-controls="workspace-sidebar" aria-expanded={!collapsed}
        aria-label={toggle} title={toggle} onClick={() => {
          document.querySelector(".studio-workspace")?.classList.toggle("sidebar-collapsed", !collapsed);
          setCollapsed(!collapsed);
        }}>
        {collapsed ? <MenuFoldOutlined /> : <MenuUnfoldOutlined />}
      </button>
      <button type="button" id="btn-open-export" title="Xuất nhãn" aria-label="Xuất nhãn">
        <ExportOutlined />
      </button>
      <button type="button" popoverTarget="workspace-settings" title="Cài đặt và phím tắt" aria-label="Cài đặt và phím tắt">
        <SettingOutlined />
      </button>
    </div>
  );
}

export function Navigation() {
  const view = timeline.useSnapshot();
  const { frame, max } = view ?? { frame: 0, max: 0 };
  const tracks = trackRows.useSnapshot();
  const anchors = tracks?.anchors ?? [];
  const [entry, setEntry] = useState<string | null>(null);
  function keyframe(dir: number) {
    dispatchEvent(new CustomEvent("egoflow-keyframe", { detail: dir }));
  }
  return (
    <nav className="frame-navigator" aria-label="Điều hướng khung hình">
      <button type="button" disabled={!anchors.some(f => f < frame)}
        title="Mốc trước ([)" aria-label="Mốc trước" onClick={() => keyframe(-1)}>
        <DoubleLeftOutlined />
      </button>
      <button type="button" disabled={frame === 0}
        title="Khung trước (←)" aria-label="Khung trước" onClick={() => view?.jump(frame - 1)}>
        <LeftOutlined />
      </button>
      <label title="Nhập số khung và nhấn Enter">
        F
        <input aria-label="Đến khung" inputMode="numeric" autoComplete="off"
          value={entry ?? frame} maxLength={String(max).length}
          onFocus={e => e.currentTarget.select()}
          onChange={e => setEntry(e.target.value.replace(/[^0-9]/g, ""))}
          onBlur={() => setEntry(null)}
          onKeyDown={e => {
            if (e.key !== "Enter" && e.key !== "Escape") return;
            e.preventDefault();
            e.stopPropagation();
            e.currentTarget.blur();
            if (e.key === "Enter" && entry) view?.jump(Math.min(max, Number(entry)));
          }}
        />
        <span>/ {max}</span>
      </label>
      <button type="button" disabled={frame >= max}
        title="Khung sau (→)" aria-label="Khung sau" onClick={() => view?.jump(frame + 1)}>
        <RightOutlined />
      </button>
      <button type="button" disabled={!anchors.some(f => f > frame)}
        title="Mốc sau (])" aria-label="Mốc sau" onClick={() => keyframe(1)}>
        <DoubleRightOutlined />
      </button>
    </nav>
  );
}
