import { SettingsHeading } from "./Settings";
import { HomeOutlined, ArrowLeftOutlined, MoonOutlined, SunOutlined, QuestionCircleOutlined } from "@ant-design/icons";
import { WorkflowActions } from "./WorkflowActions";
import { useState } from "react";
import { Logo } from "../Logo";
import { appState, updatePrefs } from "./state.js";
import { Navigation, HeaderActions } from "./StudioControls";

interface HeaderProps {
  active: boolean;
  onRole: (role: string) => boolean;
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
        <div id="workspace-settings" className="studio-settings" popover="auto" aria-label="Cài đặt Studio">
          <SettingsHeading title="Cài đặt Studio" />
          <div className="operator-controls">
            <label className="field-stack">Tên người dùng
              <input defaultValue={appState.actor} id="input-actor" type="text" maxLength={40}
                onChange={e => updatePrefs({ actor: e.currentTarget.value.trim() || "operator" })}
                onBlur={e => { e.currentTarget.value = appState.actor; }} />
            </label>
            <label className="field-stack">Vai trò
              <select defaultValue={appState.role} id="select-role"
                onChange={e => { if (!onRole(e.currentTarget.value)) e.currentTarget.value = appState.role; }}>
                <option value="labeler">Gán nhãn</option>
                <option value="reviewer">Kiểm tra</option>
                <option value="admin">Quản trị</option>
              </select>
            </label>
          </div>
          <button id="btn-theme-toggle" type="button" className="btn" onClick={toggleTheme}
            role="switch" aria-checked={theme === "dark"}>
            {theme === "dark" ? <MoonOutlined /> : <SunOutlined />} Giao diện tối
            <span className="theme-switch" />
          </button>
          <button id="btn-shortcuts" type="button" className="btn"
            onClick={e => {
              e.currentTarget.closest<HTMLElement>("[popover]")?.hidePopover();
              document.querySelector<HTMLButtonElement>('[popovertarget="workspace-settings"]')?.focus();
              document.querySelector<HTMLDialogElement>("#dialog-shortcuts")?.showModal();
            }}>
            <QuestionCircleOutlined /> Phím tắt
          </button>
        </div>
      </div>
    </header>
  );
}
