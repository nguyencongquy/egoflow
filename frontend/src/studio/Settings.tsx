import { useState } from "react";
import { CloseOutlined, ReloadOutlined, SlidersOutlined } from "@ant-design/icons";

export function SettingsHeading({ title }: { title: string }) {
  return (
    <header className="settings-heading">
      <SlidersOutlined />
      <strong>{title}</strong>
      <button type="button" aria-label="Close settings" title="Close (Esc)" className="popup-close"
        onClick={event => event.currentTarget.closest<HTMLElement>("[popover]")?.hidePopover()}>
        <CloseOutlined />
      </button>
    </header>
  );
}

export function LidarSettings() {
  const [size, setSize] = useState(1.5);
  const [brightness, setBrightness] = useState(1);
  return (
    <form id="lidar-settings" className="studio-settings" popover="auto" aria-label="LiDAR display"
      onSubmit={e => e.preventDefault()}
      onReset={e => {
        const form = e.currentTarget;
        setSize(1.5);
        setBrightness(1);
        queueMicrotask(() => form.querySelector("select")?.dispatchEvent(new Event("input")));
      }}>
      <SettingsHeading title="LiDAR display" />
      <label>Point color
        <select id="lidar-color">
          <option value="rgb">RGB camera</option>
          <option value="height">Height</option>
          <option value="mono">Monochrome</option>
        </select>
      </label>
      <label className="slider-setting">Point size
        <output>{size.toLocaleString("en-US")} px</output>
        <input id="lidar-size" type="range" defaultValue="1.5" min="1" max="4" step="0.25"
          onInput={e => setSize(e.currentTarget.valueAsNumber)} />
      </label>
      <label className="slider-setting">Brightness
        <output>{Math.round(brightness * 100)}%</output>
        <input id="lidar-brightness" type="range" defaultValue="1" min="0.6" max="1.6" step="0.05"
          onInput={e => setBrightness(e.currentTarget.valueAsNumber)} />
      </label>
      <label><input id="lidar-dim" type="checkbox" /> Dim points outside boxes while annotating</label>
      <label><input id="lidar-free-orbit" type="checkbox" defaultChecked /> Free vertical rotation</label>
      <button className="btn" type="reset"><ReloadOutlined /> Restore defaults</button>
    </form>
  );
}
