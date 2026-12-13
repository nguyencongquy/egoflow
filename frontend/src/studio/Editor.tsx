import { useLayoutEffect, useRef, useState, type PointerEvent } from "react";
import { PaneGrid, Toolbar, WorkspaceControls } from "./workspace";
import { Inspector } from "./Inspector";
import { TrackPanels } from "./TrackPanels";
import { Timeline } from "./Timeline";
import { ViewportControls } from "./ViewportControls";

function resizeSidebar(event: PointerEvent<HTMLDivElement>) {
  if (event.button !== 0) return;
  const grip = event.currentTarget;
  const panel = document.getElementById("workspace-sidebar")!;
  grip.setPointerCapture(event.pointerId);
  const initial = panel.offsetWidth;
  grip.onpointermove = (move) => {
    const width = Math.max(245, Math.min(innerWidth * 0.33, initial + event.clientX - move.clientX));
    grip.parentElement?.style.setProperty("--right", `${width}px`);
  };
  grip.onlostpointercapture = () => {
    grip.onpointermove = null;
  };
}

function ListDivider() {
  const ref = useRef<HTMLDivElement>(null);
  const [percent, setPercent] = useState(40);
  const reset = () => ref.current?.parentElement?.style.removeProperty("--list-height");
  useLayoutEffect(() => {
    const panel = ref.current!.parentElement!;
    const list = panel.querySelector<HTMLElement>(".workspace-tracks")!;
    const observer = new ResizeObserver(() => {
      if (panel.clientHeight) setPercent(Math.round(100 * list.clientHeight / panel.clientHeight));
    });
    observer.observe(list);
    observer.observe(panel);
    window.addEventListener("egoflow-reset-layout", reset);
    return () => {
      observer.disconnect();
      window.removeEventListener("egoflow-reset-layout", reset);
    };
  }, []);
  function adjust(value: number) {
    const height = Math.max(25, Math.min(60, Math.round(value)));
    ref.current!.parentElement!.style.setProperty("--list-height", height + "%");
  }
  return (
    <div
      ref={ref}
      role="separator"
      tabIndex={0}
      className="list-divider"
      aria-label="Chiều cao danh sách vật thể"
      aria-orientation="horizontal"
      aria-valuemin={Math.min(25, percent)}
      aria-valuemax={Math.max(60, percent)}
      aria-valuenow={percent}
      title="Kéo hoặc dùng ↑ ↓ để chia vùng. Nhấp đúp để đặt lại."
      onDoubleClick={reset}
      onKeyDown={(event) => {
        if (event.key === "Home") reset();
        else if (event.key === "ArrowUp" || event.key === "ArrowDown")
          adjust(percent + (event.key === "ArrowDown" ? 5 : -5));
        else return;
        event.preventDefault();
        event.stopPropagation();
      }}
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        const grip = event.currentTarget;
        grip.setPointerCapture(event.pointerId);
        const bounds = grip.parentElement!.getBoundingClientRect();
        grip.onpointermove = (move) => adjust(100 * (move.clientY - bounds.top) / bounds.height);
        grip.onlostpointercapture = () => { grip.onpointermove = null; };
      }}
    />
  );
}

export function Editor({ active }: { active: boolean }) {
  return (
    <main id="view-studio" className="view-studio" hidden={!active}>
      <div id="conflict-banner" className="conflict-banner" role="alert" hidden>
        <span>Scene updated on server while editing (revision conflict).</span>
        <button id="btn-conflict-reload" type="button" className="btn btn-sm btn-primary">
          Reload latest state
        </button>
      </div>

      <div id="locked-banner" className="locked-banner" role="status" hidden>
        <span id="locked-banner-text">Scene is locked in current workflow status.</span>
      </div>

      <div className="studio-workspace">
        <div id="workspace-toolbar" className="workspace-toolbar" aria-label="Công cụ gán nhãn">
          <WorkspaceControls>
            <Toolbar />
          </WorkspaceControls>
        </div>
        <section className="studio-center" aria-label="LiDAR viewport">
          <ViewportControls />
          <div id="workspace-grid">
            <WorkspaceControls>
              <PaneGrid />
            </WorkspaceControls>
          </div>
          <div id="frame-message" hidden role="status">
            <span></span>{" "}
            <button id="btn-retry-frame" type="button" className="btn btn-sm" hidden>
              Thử lại
            </button>
          </div>
        </section>

        <div
          className="grip"
          onPointerDown={resizeSidebar}
          data-side="right"
          title="Kéo để đổi độ rộng thanh bên"
        ></div>
        <div id="workspace-sidebar" className="workspace-sidebar">
          <TrackPanels />
          <ListDivider />
          <Inspector />
          <div id="workspace-keyframe-actions" className="workspace-keyframe-actions" hidden>
            <small id="anchor-context"></small>
            <button id="btn-next-anchor" className="btn btn-sm btn-ok" hidden>
              Mốc tiếp theo <kbd>K</kbd>
            </button>
            <button type="button" id="btn-cancel-draft" className="btn btn-sm" hidden>
              Hoàn nguyên
            </button>
            <button
              id="btn-confirm-keyframe"
              type="button"
              className="btn btn-sm btn-ok"
              title="Lưu hộp ở khung này làm mốc (K)"
            >
              Đặt mốc <kbd>K</kbd>
            </button>
          </div>
        </div>
      </div>
      <Timeline />
    </main>
  );
}
