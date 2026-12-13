import { HomeOutlined } from "@ant-design/icons";
import { WorkflowActions } from "./WorkflowActions";
import { useState } from "react";
import { Logo } from "../Logo";
import { appState, updatePrefs } from "./state.js";
import { Navigation, HeaderActions, WorkspaceControls } from "./workspace";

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
        <nav id="studio-crumb" className="studio-crumb" aria-label="Active scene" hidden>
          <a id="btn-back-queue" className="btn btn-ghost btn-sm" href="#/">
            Chọn cảnh
          </a>
          <span className="divider-v" aria-hidden="true"></span>
          <strong id="studio-scene-name" className="scene-title-inline"></strong>
          <span id="studio-status-cell" className="status-pill"></span>
          <span id="studio-rev-label" className="muted-text tabular"></span>
        </nav>
      </div>

      <div id="workspace-frame-nav" hidden={!active}>
        <WorkspaceControls>
          <Navigation />
        </WorkspaceControls>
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
        <div id="workspace-header-actions">
          <WorkspaceControls>
            <HeaderActions />
          </WorkspaceControls>
        </div>
        <button className="btn btn-sm fallback-setting" type="button" popoverTarget="workspace-settings">
          Cài đặt
        </button>
        <div id="workspace-settings" popover="auto">
          <div className="operator-controls">
            <label htmlFor="input-actor" className="visually-hidden">
              Operator name
            </label>
            <input
              defaultValue={appState.actor}
              onChange={(e) => updatePrefs({ actor: e.currentTarget.value.trim() || "operator" })}
              id="input-actor"
              type="text"
              className="input-compact"
              placeholder="Operator"
              maxLength={40}
              aria-label="Operator name"
            />
            <label htmlFor="select-role" className="visually-hidden">
              Operator role
            </label>
            <select
              defaultValue={appState.role}
              onChange={(e) => onRole(e.currentTarget.value)}
              id="select-role"
              className="select-compact"
              aria-label="Operator role"
            >
              <option value="labeler">Labeler</option>
              <option value="reviewer">Reviewer</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <button
            onClick={() => document.querySelector<HTMLDialogElement>("#dialog-shortcuts")?.showModal()}
            id="btn-shortcuts"
            type="button"
            className="btn btn-sm"
            title="Keyboard shortcuts"
          >
            Phím tắt
          </button>
          <button
            id="btn-theme-toggle"
            type="button"
            className="btn btn-sm"
            onClick={toggleTheme}
            aria-pressed={theme === "light"}
            title="Toggle light or dark theme"
          >
            {theme === "light" ? "Dark" : "Light"}
          </button>
        </div>
      </div>
    </header>
  );
}
