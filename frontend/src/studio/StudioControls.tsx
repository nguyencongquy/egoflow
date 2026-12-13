import { useState } from "react";
import { Tooltip } from "antd";
import {
  AimOutlined, AppstoreOutlined, BorderOutlined, DoubleLeftOutlined, DoubleRightOutlined,
  ExportOutlined, FlagOutlined, LeftOutlined, MenuFoldOutlined, MenuUnfoldOutlined,
  QuestionCircleOutlined, RightOutlined, RollbackOutlined, SelectOutlined, SettingOutlined,
} from "@ant-design/icons";
import { timeline, trackRows } from "./editorState";

const tools = [
  { key: "select", name: "Select", hint: "Select object (V)", Icon: SelectOutlined },
  { key: "draw", name: "Draw box", hint: "Draw box (N)", Icon: BorderOutlined },
  { key: "pin", name: "Pin issue", hint: "Pin QC issue (I)", Icon: FlagOutlined },
];

export function Toolbar() {
  function resetLayout() {
    document.querySelector<HTMLElement>(".studio-workspace")?.style.removeProperty("--right");
    dispatchEvent(new Event("egoflow-reset-layout"));
  }
  return (
    <aside id="workspace-toolbar" aria-label="Annotation tools">
      <div role="group" aria-label="Pointer mode">
        {tools.map(({ key, name, hint, Icon }) => (
          <Tooltip key={key} title={hint} placement="right">
            <button type="button" id={"btn-tool-" + key} data-tool={key}
              aria-label={hint} aria-pressed={key === "select"}>
              <Icon /> {name}
            </button>
          </Tooltip>
        ))}
      </div>
      <div role="group" aria-label="Edit">
        <button type="button" id="btn-focus-box" disabled title="Focus on object">
          <AimOutlined /> Focus
        </button>
        <button type="button" id="btn-undo" disabled title="Undo (Ctrl/Cmd+Z)">
          <RollbackOutlined /> Undo
        </button>
      </div>
      <div role="group" aria-label="Workspace">
        <button type="button" onClick={resetLayout} title="Reset layout and panel sizes">
          <AppstoreOutlined /> Reset
        </button>
        <button type="button" title="Keyboard shortcuts"
          onClick={() => document.querySelector<HTMLDialogElement>("#dialog-shortcuts")?.showModal()}>
          <QuestionCircleOutlined /> Keyboard shortcuts
        </button>
      </div>
    </aside>
  );
}

export function HeaderActions() {
  const [collapsed, setCollapsed] = useState(false);
  const toggle = collapsed ? "Show sidebar" : "Hide sidebar";
  return (
    <div id="workspace-header-actions">
      <button type="button" aria-controls="workspace-sidebar" aria-expanded={!collapsed}
        aria-label={toggle} title={toggle} onClick={() => {
          document.querySelector(".studio-workspace")?.classList.toggle("sidebar-collapsed", !collapsed);
          setCollapsed(!collapsed);
        }}>
        {collapsed ? <MenuFoldOutlined /> : <MenuUnfoldOutlined />}
      </button>
      <button type="button" id="btn-open-export" title="Export labels" aria-label="Export labels">
        <ExportOutlined />
      </button>
      <button type="button" popoverTarget="workspace-settings" title="Settings and shortcuts" aria-label="Settings and shortcuts">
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
    <nav className="frame-navigator" aria-label="Frame navigation">
      <button type="button" disabled={!anchors.some(f => f < frame)}
        title="Previous anchor ([)" aria-label="Previous anchor" onClick={() => keyframe(-1)}>
        <DoubleLeftOutlined />
      </button>
      <button type="button" disabled={frame === 0}
        title="Previous frame (←)" aria-label="Previous frame" onClick={() => view?.jump(frame - 1)}>
        <LeftOutlined />
      </button>
      <label title="Enter a frame number and press Enter">
        F
        <input aria-label="Go to frame" inputMode="numeric" autoComplete="off"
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
        title="Next frame (→)" aria-label="Next frame" onClick={() => view?.jump(frame + 1)}>
        <RightOutlined />
      </button>
      <button type="button" disabled={!anchors.some(f => f > frame)}
        title="Next anchor (])" aria-label="Next anchor" onClick={() => keyframe(1)}>
        <DoubleRightOutlined />
      </button>
    </nav>
  );
}
