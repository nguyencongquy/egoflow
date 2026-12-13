import { HomeOutlined, ArrowLeftOutlined } from "@ant-design/icons";
import { WorkflowActions } from "./WorkflowActions";
import { useState } from "react";
import { Logo } from "../Logo";
import { appState, updatePrefs } from "./state.js";
import { Navigation, HeaderActions } from "./StudioControls";

interface HeaderProps {
  active: boolean;
  onRole: (role: string) => void;
}

export function StudioHeader({ active, onRole }: HeaderProps) {
  const [theme, setTheme] = useState(appState.theme);
  function toggleTheme() {
    const next = theme === "light" ? "dark" : "light";
    updatePrefs({ theme: next });
    setTheme(next);
    document.body.dataset.theme = next;
  }
  return (
    <header id="top-bar" className="top-bar">
      <div className="top-bar-left">
        <a id="nav-queue-link" className="brand" href="/">
          <Logo />
        </a>
        <nav id="studio-crumb" className="studio-crumb" aria-label="Cảnh hiện tại" hidden>
          <a id="btn-back-queue" aria-label="Chọn cảnh" title="Chọn cảnh" className="btn btn-ghost btn-sm" href="#/">
            <ArrowLeftOutlined /> <span>Chọn cảnh</span>
          </a>
          <strong id="studio-scene-name" className="scene-title-inline"></strong>
          <span id="studio-status-cell" className="status-pill"></span>
          <span id="studio-rev-label" className="muted-text tabular"></span>
        </nav>
      </div>

      <div id="workspace-frame-nav" hidden={!active}>
        <Navigation />
      </div>
      <div className="top-bar-right">
        {!active && (
          <a href="/" className="queue-back">
            <HomeOutlined /> Trang chủ
          </a>
        )}
        <div id="studio-workflow-actions" className="workflow-actions" hidden={!active}>
          <WorkflowActions />
        </div>
        <span id="workspace-save-state" role="status" hidden={!active}>
          Đã đồng bộ
        </span>
        <HeaderActions />
        <div id="workspace-settings" popover="auto">
          <strong>Cài đặt Studio</strong>
          <div className="operator-controls">
            <label htmlFor="input-actor" className="visually-hidden">
              Tên người dùng
            </label>
            <input
              defaultValue={appState.actor}
              onChange={(e) => updatePrefs({ actor: e.currentTarget.value.trim() || "operator" })}
              id="input-actor"
              type="text"
              className="input-compact"
              placeholder="Tên người dùng"
              maxLength={40}
              aria-label="Tên người dùng"
            />
            <label htmlFor="select-role" className="visually-hidden">
              Vai trò
            </label>
            <select
              defaultValue={appState.role}
              onChange={(e) => onRole(e.currentTarget.value)}
              id="select-role"
              className="select-compact"
              aria-label="Vai trò"
            >
              <option value="labeler">Gán nhãn</option>
              <option value="reviewer">Kiểm tra</option>
              <option value="admin">Quản trị</option>
            </select>
          </div>
          <button
            onClick={() => document.querySelector<HTMLDialogElement>("#dialog-shortcuts")?.showModal()}
            id="btn-shortcuts"
            type="button"
            className="btn btn-sm"
            title="Phím tắt"
          >
            Phím tắt
          </button>
          <button
            id="btn-theme-toggle"
            type="button"
            className="btn btn-sm"
            onClick={toggleTheme}
            aria-pressed={theme === "light"}
            title="Đổi giao diện"
          >
            {theme === "light" ? "Chế độ tối" : "Chế độ sáng"}
          </button>
        </div>
      </div>
    </header>
  );
}
