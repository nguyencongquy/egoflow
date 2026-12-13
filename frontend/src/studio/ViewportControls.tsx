import { SettingsHeading } from "./Settings";
import { HistoryOutlined, LayoutOutlined, ScanOutlined, SlidersOutlined } from "@ant-design/icons";

export function ViewportControls() {
  return (
    <div className="viewport-bar">
      <div className="viewport-bar-group">
        <label className="draw-class">
          New class <select id="draw-class" className="select-compact"></select>
        </label>
        <label className="view-layout">
          <LayoutOutlined />
          <select id="pane-layout" className="select-compact" aria-label="View layout">
            <option value="wide">Expanded</option>
            <option value="lidar">Large LiDAR</option>
            <option value="classic">Overview</option>
          </select>
        </label>
      </div>

      <div className="viewport-bar-group">
        <button type="button" id="section-options" className="btn btn-xs" popoverTarget="section-settings">
          <SlidersOutlined /> Projections
        </button>
        <div id="section-settings" className="section-settings studio-settings" popover="auto" aria-label="Projections">
          <SettingsHeading title="Projection settings" />
          <div className="section-options">
            <label>
              Slice{" "}
              <select id="section-depth" defaultValue="3">
                  <option value="1">+1 m</option>
                  <option value="3">+3 m</option>
                  <option value="6">+6 m</option>
              </select>
            </label>
            <label>
              <input type="checkbox" id="section-axes" defaultChecked /> XYZ axes
            </label>
          </div>
          <dl>
            <dt>Inside box</dt>
            <dd>Move box</dd>
            <dt>Edge / corner</dt>
            <dd>Resize one or two dimensions</dd>
            <dt>Alt + drag</dt>
            <dd>5× finer adjustment</dd>
            <dt>Shift + drag horizontally</dt>
            <dd>Rotate box</dd>
            <dt>Esc while dragging</dt>
            <dd>Cancel drag</dd>
            <dt>Double-click</dt>
            <dd>Reset view</dd>
          </dl>
          <p>Drag empty space or right-drag to pan. Scroll to zoom at the pointer.</p>
          <p>Enable 360° to rotate the view. Disable it to edit the box.</p>
          <strong>Perspective · LiDAR</strong>
          <p>Left-drag to orbit, right-drag to pan. Alt + double-click a LiDAR point to focus.</p>
        </div>
        <button id="btn-reset-cam" type="button" className="btn btn-xs" title="Reset view (R)">
          <ScanOutlined /> Overview
        </button>
        <button id="btn-open-audit" type="button" className="btn btn-xs">
          <HistoryOutlined /> History
        </button>
      </div>
    </div>
  );
}
