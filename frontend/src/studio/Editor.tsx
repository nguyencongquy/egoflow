import type { PointerEvent } from "react";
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
