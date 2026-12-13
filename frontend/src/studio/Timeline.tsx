import { useLayoutEffect, useRef, useState } from "react";
import {
  DownOutlined,
  UpOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
  CaretRightFilled,
  PauseOutlined,
} from "@ant-design/icons";
import { timeline, playback } from "./editorState";
import "./timeline.css";
import { formatElapsed } from "./state.js";

type Marker = [symbol: string, kind: string, text: string];
const sources: Record<string, Marker> = {
  keyframe: ["●", "keyframe", "Mốc đã xác nhận"],
  interpolated: ["▪", "interpolated", "Nội suy"],
  propagated: ["▫", "propagated", "Ngoại suy"],
  prelabel: ["▸", "prelabel", "Nhãn gợi ý"],
};

const legend: Marker[] = [
  ["●", "keyframe", "Mốc"],
  ["◆", "reference-anchor", "Tham chiếu"],
  ["▸", "prelabel", "Gợi ý"],
  ["▪", "interpolated", "Nội suy"],
  ["▫", "propagated", "Ngoại suy"],
  ["◇", "preview", "Xem trước"],
  ["×", "outside", "Vắng"],
  ["?", "review", "Đề xuất"],
  ["✓", "reviewed", "Đã duyệt"],
  ["!", "issue", "QC"],
];

export function Timeline() {
  const view = timeline.useSnapshot();
  const playing = playback.useSnapshot() ?? false;
  const [expanded, setExpanded] = useState(false);
  const strip = useRef<HTMLDivElement>(null);
  const playLabel = playing ? "Tạm dừng" : "Phát";
  const detailLabel = expanded ? "Thu gọn dòng thời gian" : "Mở rộng dòng thời gian";

  useLayoutEffect(() => {
    const row = strip.current;
    if (!row) return;
    // Limit scrolling to the frame strip so playback never shifts the workspace.
    function revealFrame() {
      const active = row?.querySelector<HTMLElement>(".is-active");
      if (!row || !active) return;
      const left = active.offsetLeft;
      const right = left + active.offsetWidth;
      if (left < row.scrollLeft) row.scrollLeft = left;
      else if (right > row.scrollLeft + row.clientWidth) row.scrollLeft = right - row.clientWidth;
    }
    revealFrame();
    const observer = new ResizeObserver(revealFrame);
    observer.observe(row);
    return () => observer.disconnect();
  }, [view?.frame, expanded]);

  return (
    <footer className={expanded ? "timeline-dock expanded" : "timeline-dock"} aria-label="Dòng thời gian">
      <div className="timeline-controls">
        <button
          id="btn-timeline-detail"
          type="button"
          title={detailLabel}
          aria-label={detailLabel}
          aria-controls="timeline-detail"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? <DownOutlined /> : <UpOutlined />}
        </button>
        <button
          id="btn-prev-frame"
          type="button"
          title="Khung trước (A / ←)"
          aria-label="Khung trước"
          disabled={!view || view.frame === 0}
        >
          <StepBackwardOutlined />
        </button>
        <button
          id="btn-play-toggle"
          type="button"
          title={`${playLabel} (Space)`}
          aria-label={playLabel}
          disabled={!view || view.max === 0}
        >
          {playing ? <PauseOutlined /> : <CaretRightFilled />}
        </button>
        <button
          id="btn-next-frame"
          type="button"
          title="Khung sau (D / →)"
          aria-label="Khung sau"
          disabled={!view || view.frame === view.max}
        >
          <StepForwardOutlined />
        </button>
        <span id="timeline-frame-label" className="tabular frame-readout">
          F{view?.frame ?? 0} <span>/ {view?.max ?? 0}</span>
        </span>
        <span id="timeline-sensor-warn" className="badge badge-danger" hidden={!view?.sensorMissing}>
          Thiếu LiDAR
        </span>
      </div>
      <div id="timeline-detail" hidden={!expanded}>
        <div className="timeline-meta">
          <span id="timeline-elapsed-label" className="tabular">
            {view ? `${formatElapsed(view.elapsed)} / ${formatElapsed(view.duration)}` : "+0.0s / +0.0s"}
          </span>
          <span id="timeline-box-count" className="tabular" />
          <span
            id="timeline-track-meta"
            className="tabular"
            title={view?.trackLabel}
            hidden={!view?.trackLabel}
          >
            {view?.trackLabel}
          </span>
        </div>
        <div className="timeline-legend" aria-label="Chú giải dòng thời gian">
          {legend.map(([symbol, kind, label]) => (
            <span key={kind}>
              <b className={`frame-glyph frame-${kind}`} aria-hidden="true">
                {symbol}
              </b>
              {label}
            </span>
          ))}
        </div>
      </div>
      <div id="research-chart" className="research-chart" aria-label="IoU theo khung" hidden></div>
      <div id="timeline-strip" ref={strip} className="timeline-strip" role="group" aria-label="Chọn khung hình">
        {view?.frames.map((frame) => {
          const i = frame.frame_index;
          const point = view.points.get(i);
          const source = point && sources[point.source];
          const preview = i === view.frame && view.preview;
          const absent = view.absent.has(i);
          const suggested = view.suggested.has(i);
          const missing = frame.sensor_available === false;
          const marks: Marker[] = [];
          const labels = [`F${i} (${formatElapsed(frame.elapsed_s)})`];
          if (source) {
            marks.push(
              point?.source === "keyframe" && point.research_seed
                ? ["◆", "reference-anchor", "Mốc tham chiếu"]
                : source,
            );
          }
          if (preview) {
            marks.push(["◇", "preview", "Xem trước · chưa lưu"]);
          }
          if (point?.review_state === "reviewed_accepted") marks.push(["✓", "reviewed", "Đã duyệt"]);
          if (view.selected && !point && !preview && !absent) labels.push("Chưa gán nhãn");
          if (absent) {
            marks.push(["×", "outside", "Vắng"]);
          }
          if (suggested) {
            marks.push(["?", "review", "Có đề xuất kiểm tra"]);
          }
          if (frame.open_issues > 0) marks.push(["!", "issue", "Có lỗi QC"]);
          labels.push(...marks.map((marker) => marker[2]));
          if (missing) labels.push("Thiếu dữ liệu LiDAR");
          const classes = [
            "frame-cell",
            i === view.frame && "is-active",
            absent && "is-absent",
            suggested && "is-suggested-review",
            missing && "is-no-sensor",
          ];
          return (
            <button
              key={i}
              type="button"
              className={classes.filter(Boolean).join(" ")}
              title={labels.join(" · ")}
              aria-current={i === view.frame ? "step" : undefined}
              aria-label={labels.join(" · ")}
              onClick={() => view.jump(i)}
            >
              <span>{i}</span>
              <span className="frame-markers">
                {marks.map(([symbol, kind, label]) => (
                  <span key={kind} className={`frame-glyph frame-${kind}`} title={label} aria-hidden="true">
                    {symbol}
                  </span>
                ))}
              </span>
            </button>
          );
        })}
      </div>
    </footer>
  );
}
