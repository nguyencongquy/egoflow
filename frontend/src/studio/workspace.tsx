import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { boxReadout } from "./editorState";
import { CameraPane, LidarPane, SectionPane } from "./Panes";
import { App, ConfigProvider } from "antd";
import {
  CompressOutlined, ExpandOutlined, MinusOutlined, PlusOutlined,
  ReloadOutlined, ScanOutlined, SwapOutlined, VideoCameraOutlined,
} from "@ant-design/icons";
const tokens = {
  colorPrimary: "#08766e",
  colorTextBase: "#1c303b",
  colorBorder: "#d4dee4",
  borderRadius: 5,
  fontSize: 13,
  controlHeight: 28,
};
const byId = (id: string) => document.getElementById(id);
const click = (id: string) => byId(id)?.click();
const panes = [
  { key: "main", content: <LidarPane />, source: "viewport-grid", title: "Perspective · LiDAR" },
  { key: "top", content: <SectionPane view="top" />, source: "pane-top", title: "Top · Trên" },
  { key: "front", content: <SectionPane view="front" />, source: "pane-front", title: "Trước / Sau" },
  { key: "side", content: <SectionPane view="side" />, source: "pane-side", title: "Side · Bên" },
  { key: "rgb", content: <CameraPane />, source: "camera-strip", title: "Camera RGB" },
];
function PaneIcon({ view }: { view: string }) {
  if (view === "main") return <ScanOutlined />;
  if (view === "rgb") return <VideoCameraOutlined />;
  const side = view === "side" || view === "front";
  return (
    <svg className="pane-cube" viewBox="0 0 20 20" aria-hidden="true"
      stroke="currentColor" strokeLinejoin="round" strokeWidth="1.3">
      <path d="M2 5.5 10 1.5 18 5.5 10 9.5Z" fill={side ? "none" : "currentColor"} />
      <path d="M2 5.5 10 9.5V18.5L2 14.5Z" fill={view === "side" ? "currentColor" : "none"} />
      <path d="M18 5.5 10 9.5V18.5L18 14.5Z" fill={view === "front" ? "currentColor" : "none"} />
    </svg>
  );
}

export function PaneGrid() {
  const container = useRef<HTMLDivElement>(null);
  const [order, setOrder] = useState(panes.map((p) => p.key));
  const [maximized, setMaximized] = useState<string>();
  const [rear, setRear] = useState(true);
  const measurements = boxReadout.useAvailable();
  const [rgb, setRgb] = useState(false);
  const [wide, setWide] = useState(true);
  const [wideSplit, setWideSplit] = useState([56, 61, 33, 66]);
  const [split, setSplit] = useState([68, 66, 33, 66]);
  const [width, height, first, second] = wide ? wideSplit : split;
  const active = rgb ? "rgb" : maximized;

  useLayoutEffect(() => {
    const strip = byId("camera-strip")!;
    const observer = new MutationObserver(() => setRgb(strip.classList.contains("zoom")));
    observer.observe(strip, { attributes: true, attributeFilter: ["class"] });
    const layout = byId("pane-layout") as HTMLSelectElement;
    function changeLayout() {
      setWide(layout.value !== "classic");
      setWideSplit(layout.value === "lidar" ? [73, 70, 33, 66] : [56, 61, 33, 66]);
      setMaximized(undefined);
      if (strip.classList.contains("zoom")) click("zoom-out");
    }
    layout.addEventListener("change", changeLayout);
    changeLayout();
    function reset() {
      layout.value = "wide";
      layout.dispatchEvent(new Event("change"));
      setOrder(panes.map((p) => p.key));
      setSplit([68, 66, 33, 66]);
    }
    function showLidar() {
      setMaximized((key) => (key === "main" ? key : undefined));
    }
    addEventListener("egoflow-reset-layout", reset);
    addEventListener("egoflow-show-lidar", showLidar);
    return () => {
      layout.removeEventListener("change", changeLayout);
      observer.disconnect();
      removeEventListener("egoflow-reset-layout", reset);
      removeEventListener("egoflow-show-lidar", showLidar);
    };
  }, []);

  function resize(e: React.PointerEvent<HTMLSpanElement>, slot: number) {
    const handle = e.currentTarget;
    const rect = container.current;
    if (!rect) return;
    const bounds = rect.getBoundingClientRect();
    const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));
    handle.setPointerCapture(e.pointerId);
    handle.onpointermove = (event) => {
      const dx = (100 * (event.clientX - e.clientX)) / bounds.width;
      const dy = (100 * (event.clientY - e.clientY)) / bounds.height;
      if (wide) {
        setWideSplit([
          slot === 0 ? clamp(width + dx, 35, 75) : width,
          slot === 0 || slot === 4 ? clamp(height + dy, 40, 78) : height,
          slot === 1 ? clamp(first + dx, 21, second - 21) : first,
          slot === 2 ? clamp(second + dx, first + 21, 79) : second,
        ]);
        return;
      }
      setSplit([
        slot === 0 ? clamp(width + dx, 40, 78) : width,
        slot === 0 || slot === 3 ? clamp(height + dy, 45, 78) : height,
        slot === 1 ? clamp(first + (dy * 100) / height, 22, second - 22) : first,
        slot === 2 ? clamp(second + (dy * 100) / height, first + 22, 78) : second,
      ]);
    };
    handle.onlostpointercapture = () => {
      handle.onpointermove = null;
    };
  }

  const positions = wide
    ? [
        [0, 0, width, height],
        [0, height, first, 100 - height],
        [first, height, second - first, 100 - height],
        [second, height, 100 - second, 100 - height],
        [width, 0, 100 - width, height],
      ]
    : [
        [0, 0, width, height],
        [width, 0, 100 - width, (height * first) / 100],
        [width, (height * first) / 100, 100 - width, (height * (second - first)) / 100],
        [width, (height * second) / 100, 100 - width, (height * (100 - second)) / 100],
        [0, height, 100, 100 - height],
      ];
  return (
    <div ref={container} className={wide ? "split-grid wide" : "split-grid"}>
      {panes.map((pane) => {
        const slot = order.indexOf(pane.key);
        const title = pane.key === "front" ? (rear ? "Back · Sau" : "Front · Trước")
          : pane.key === "rgb" && measurements ? "Thông số hộp · LiDAR" : pane.title;
        const section = pane.key !== "main" && pane.key !== "rgb";
        const expand = active === pane.key ? "Thu về bố cục" : "Phóng to " + title;
        const [x, y, w, h] = positions[slot];
        return (
          <section
            key={pane.key}
            data-pane={pane.key}
            aria-labelledby={`pane-title-${pane.key}`}
            style={{
              left: x + "%",
              top: y + "%",
              width: "calc(" + w + "% - 5px)",
              height: "calc(" + h + "% - 5px)",
            }}
            className={
              "workspace-pane " + (active === pane.key ? "pane-maximized" : active ? "pane-dimmed" : "")
            }
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const from = order.indexOf(e.dataTransfer.getData("application/x-egoflow-pane"));
              if (from < 0 || active) return;
              const next = [...order];
              [next[slot], next[from]] = [next[from], next[slot]];
              setOrder(next);
            }}
          >
            <header className="pane-header">
              <span
                className="pane-drag"
                id={`pane-title-${pane.key}`}
                draggable={!active}
                title="Kéo để đổi chỗ hai ô"
                onDragStart={(e) => e.dataTransfer.setData("application/x-egoflow-pane", pane.key)}
              >
                <PaneIcon view={pane.key === "rgb" && measurements ? "main" : pane.key} />
                <span className="pane-name">
                  <span>{title}</span>
                  {section && <span className="section-yaw" title="Góc xoay hộp (Yaw)" />}
                </span>
              </span>
              {pane.key === "main" && (
                <>
                  <span className="navigation-hint">Trái xoay · Phải dịch · Cuộn zoom</span>
                  <span id="draw-hint" role="status" hidden />
                </>
              )}
              <span className="pane-actions">
                {pane.key === "front" && (
                  <button
                    type="button"
                    className="face-toggle"
                    aria-label="Đổi mặt trước hoặc mặt sau"
                    title={rear ? "Xem từ phía trước" : "Xem từ phía sau"}
                    onClick={() => {
                      setRear(!rear);
                      dispatchEvent(new CustomEvent("egoflow-rear", { detail: !rear }));
                    }}
                  >
                    <SwapOutlined />
                  </button>
                )}
                {section && (
                  <button
                    type="button"
                    className="orbit-btn"
                    aria-label={"Xoay 360° · " + title}
                    title="Kéo để xoay góc nhìn. Bấm lại để chỉnh hộp."
                    onClick={() =>
                      byId(pane.source)?.querySelector("canvas")?.dispatchEvent(new Event("orbit-toggle"))
                    }
                  >
                    360°
                  </button>
                )}
                {(pane.key !== "rgb" || !measurements) &&
                  [0.8, 1.25].map((factor) => (
                    <button
                      key={factor}
                      className="zoom-step"
                      type="button"
                      title={factor > 1 ? "Phóng gần" : "Thu xa"}
                      aria-label={(factor > 1 ? "Zoom vào " : "Zoom ra ") + title}
                      onClick={() =>
                        dispatchEvent(new CustomEvent("egoflow-zoom", { detail: { pane: pane.key, factor } }))
                      }
                    >
                      {factor > 1 ? <PlusOutlined /> : <MinusOutlined />}
                    </button>
                  ))}
                {(section || (pane.key === "rgb" && !measurements)) && (
                  <button type="button" className="pane-reset" title="Đặt lại góc nhìn"
                    aria-label={"Đặt lại " + title}
                    onClick={() => byId(pane.source)?.querySelector("canvas")?.dispatchEvent(new Event("reset-view"))}>
                    <ReloadOutlined />
                  </button>
                )}
                <button type="button" className="pane-expand" title={expand} aria-label={expand}
                  onClick={() => {
                    if (rgb) click("zoom-out");
                    setMaximized(active ? undefined : pane.key);
                  }}
                >
                  {active === pane.key ? <CompressOutlined /> : <ExpandOutlined />}
                </button>
              </span>
            </header>
            <div className="pane-body">{pane.content}</div>
            {!active && slot !== (wide ? 3 : 4) && (
              <span
                className={"pane-resize slot-" + slot}
                title="Kéo để đổi kích thước"
                onPointerDown={(e) => resize(e, slot)}
              />
            )}
          </section>
        );
      })}
    </div>
  );
}

export function WorkspaceTheme({ children }: { children: ReactNode }) {
  return (
    <ConfigProvider componentSize="small" theme={{ token: tokens }}>
      {children}
    </ConfigProvider>
  );
}

export { App as WorkspaceControls };
