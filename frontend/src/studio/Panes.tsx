import { LidarSettings, SettingsHeading } from "./Settings";
import {
  AimOutlined, AppstoreOutlined, BorderOutlined, CloudOutlined, FullscreenOutlined,
  ReloadOutlined, RotateLeftOutlined, RotateRightOutlined, SettingOutlined,
  EyeOutlined,
} from "@ant-design/icons";
import { boxReadout } from "./editorState";

export function LidarPane() {
  return (
    <div id="viewport-grid" className="viewport-grid" data-mode="3d">
      <div id="three-wrap" className="canvas-pane">
        <div
          id="three-mount"
          className="three-mount"
          tabIndex={0}
          aria-label="3D LiDAR point cloud"
        ></div>
        <div className="lidar-controls">
          <div className="lidar-tools" role="group" aria-label="LiDAR display mode">
            <button type="button" data-lidar-mode="overview" aria-pressed="true">
              Overview
            </button>
            <button type="button" data-lidar-mode="annotation" aria-pressed="false">
              Annotate
            </button>
            <label id="lidar-box-toggle" title="Show boxes in overview">
              <input id="lidar-overview-boxes" defaultChecked type="checkbox" /> Boxes
            </label>
          </div>
          <div className="lidar-tools lidar-actions" role="group" aria-label="LiDAR camera controls">
            <button type="button" id="lidar-focus" title="Focus on object" aria-label="Focus LiDAR" disabled>
              <AimOutlined /><span>Focus</span>
            </button>
            <button type="button" id="lidar-views-button" popoverTarget="lidar-views"
              aria-label="LiDAR view" title="Choose view and rotation">
              <EyeOutlined /><span>View</span>
            </button>
            <button type="button" id="lidar-reset" title="Reset view (R)" aria-label="Reset LiDAR view">
              <ReloadOutlined /><span>Reset</span>
            </button>
            <button type="button" id="lidar-fullscreen" aria-label="Full-screen LiDAR"
              aria-pressed="false" title="Full-screen LiDAR">
              <FullscreenOutlined />
            </button>
          </div>
          <button type="button" id="lidar-settings-button" popoverTarget="lidar-settings"
            aria-label="LiDAR display settings" title="LiDAR display settings">
            <SettingOutlined />
          </button>
        </div>
        <div id="lidar-views" popover="auto" className="studio-settings" aria-label="LiDAR view">
          <SettingsHeading title="LiDAR view" />
          <label htmlFor="lidar-preset">View</label>
          <select id="lidar-preset" aria-label="3D LiDAR view">
            <option value="perspective">Perspective</option>
            <option value="top">Top</option>
            <option value="front">Front</option>
            <option value="rear">Rear</option>
            <option value="side">Side</option>
          </select>
          <button type="button" data-lidar-rotate="-15" aria-label="Rotate left 15 degrees">
            <RotateLeftOutlined /> Left 15°
          </button>
          <button type="button" data-lidar-rotate="15" aria-label="Rotate right 15 degrees">
            <RotateRightOutlined /> Right 15°
          </button>
        </div>
        <LidarSettings />
        <div className="lidar-footer">
          <output id="lidar-rgb-status" className="lidar-status" aria-live="off"></output>
          <label className="ego-toggle" title="Reference model · Arrow shows the front of the vehicle">
            <input type="checkbox" id="lidar-ego" defaultChecked /> Sensor<span> vehicle</span>
          </label>
        </div>
        <div id="three-fallback" className="three-fallback" hidden>
          <p>WebGL is unavailable in this browser.</p>
        </div>
      </div>
    </div>
  );
}

function LidarReadout() {
  const frame = boxReadout.useSnapshot();
  if (!frame) return null;
  const box = frame.selected;
  const values = box ? [box.size[1], box.size[0], box.size[2], ...box.center] : [];
  return (
    <div className="lidar-readout">
      {box ? (
        <>
          <div className="readout-heading">
            <strong>
              <AimOutlined /> {box.name}
            </strong>
            <span>Yaw {box.yaw.toFixed(1)}°</span>
          </div>
          <dl>
            {["Length", "Width", "Height", "Center X", "Center Y", "Center Z"].map((label, i) => {
              const value = values[i];
              return (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>
                    {value.toFixed(2)} <small>m</small>
                  </dd>
                </div>
              );
            })}
          </dl>
          {box.editable && (
            <p className="readout-tips">
              <kbd>Alt</kbd> Fine adjustment <kbd>Shift</kbd> Rotate <kbd>K</kbd> Set anchor
            </p>
          )}
        </>
      ) : (
        <div className="readout-empty">
          <AimOutlined />
          <strong>Select an object</strong>
          <span>Inspect box size and position in LiDAR.</span>
        </div>
      )}
    </div>
  );
}

export function CameraPane() {
  return (
    <section id="camera-strip" className="pane-source">
      <div className="rgb-tools">
        <select id="camera-choice" className="select-compact" aria-label="Camera view"></select>
        <button type="button" id="zoom-out" hidden title="Back to camera grid">
          <AppstoreOutlined /> 6 cameras
        </button>
        <label title="Show 3D boxes">
          <input id="rgb-boxes" aria-label="3D boxes" type="checkbox" defaultChecked />
          <BorderOutlined /> <span>3D boxes</span>
        </label>
        <label title="Show LiDAR points">
          <input id="rgb-points" aria-label="LiDAR points" type="checkbox" />
          <CloudOutlined /> <span>LiDAR</span>
        </label>
      </div>
      <LidarReadout />
      <div id="rgb-grid"></div>
      <small id="rgb-status">Click image to enlarge</small>
    </section>
  );
}

const sections = {
  top: ["Top", "top"],
  front: ["Rear", "rear"],
  side: ["Side", "side"],
};

export function SectionPane({ view }: { view: keyof typeof sections }) {
  const [label, face] = sections[view];
  return (
    <div className="pane-source" id={`pane-${view}`}>
      <canvas width={560} height={280} tabIndex={-1} aria-label={label} hidden />
      <p>Select a box to see the {face}.</p>
    </div>
  );
}
