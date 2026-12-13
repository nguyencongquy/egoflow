import { useLayoutEffect, useRef } from "react";
import { SearchOutlined } from "@ant-design/icons";
import { BatchPreview, SegmentLists, QualityLists } from "./ReviewLists";
import { classChoices, trackRows } from "./editorState";
import { getClassColor, trackName } from "./state.js";

export function TrackPanels() {
  return (
    <aside className="studio-left workspace-tracks" aria-label="Danh sách vật thể và kiểm tra">
      <div className="rail-tabs rail-tabs-3" role="tablist" aria-label="Nội dung thanh bên">
        <button
          id="tab-tracks"
          type="button"
          className="rail-tab is-active"
          role="tab"
          aria-selected="true"
          data-rail="tracks"
        >
          Vật thể{" "}
          <span id="tracks-count" className="tabular">
            0
          </span>
        </button>
        <button
          id="tab-classes"
          type="button"
          className="rail-tab"
          role="tab"
          aria-selected="false"
          data-rail="classes"
        >
          Lớp
        </button>
        <button
          id="tab-segments"
          title="Đoạn chưa duyệt"
          type="button"
          className="rail-tab"
          role="tab"
          aria-selected="false"
          data-rail="segments"
        >
          Đoạn{" "}
          <span id="segments-count" className="tabular">
            0
          </span>
        </button>
        <button
          id="tab-qa"
          title="Cảnh báo tự động và lỗi đang mở"
          type="button"
          className="rail-tab"
          role="tab"
          aria-selected="false"
          data-rail="qa"
        >
          QC{" "}
          <span id="qa-count" className="tabular">
            0
          </span>
        </button>
      </div>
      <TrackList />
      <ClassList />
      <Segments />
      <QualityChecks />
    </aside>
  );
}

function TrackList() {
  const list = useRef<HTMLUListElement>(null);
  const view = trackRows.useSnapshot();
  const selected = view?.selected;
  const position = view?.tracks.findIndex((t) => t.track_id === selected);
  useLayoutEffect(() => {
    const panel = list.current;
    if (!panel || !selected || position === -1) return;
    const row = panel.querySelector<HTMLElement>(".is-selected");
    if (!row) return;
    const reveal = () => {
      const { top, bottom } = row.getBoundingClientRect();
      const bounds = panel.getBoundingClientRect();
      if (top < bounds.top) panel.scrollTop += top - bounds.top;
      else if (bottom > bounds.bottom) panel.scrollTop += bottom - bounds.bottom;
    };
    reveal();
    const observer = new ResizeObserver(reveal);
    observer.observe(panel);
    return () => observer.disconnect();
  }, [selected, position]);
  return (
    <section id="panel-tracks" className="rail-panel" aria-label="Danh sách vật thể">
      <div className="track-search-bar">
        <label className="track-search">
          <SearchOutlined />
          <input
            id="track-filter-input"
            type="search"
            aria-label="Tìm vật thể theo tên hoặc ID"
            placeholder="Tìm tên, ID"
          />
        </label>
        <select id="class-filter-select" className="select-compact" aria-label="Lọc theo lớp">
          <option value="all">Tất cả lớp</option>
        </select>
      </div>
      <div className="track-columns">
        <label title="Chỉ liệt kê vật thể có hộp trong khung hiện tại">
          <input id="tracks-in-frame" type="checkbox" /> Chỉ khung này
        </label>
        <span>Khung</span>
        <span>Mốc</span>
      </div>
      <ul ref={list} id="track-list" className="track-list" aria-label="Vật thể trong cảnh">
        {view && !view.tracks.length && (
          <li className="track-empty">
            <span>{view.emptyMessage}</span>
            {view.filtered && (
              <button className="btn btn-xs" onClick={view.clearFilters}>
                Xóa bộ lọc
              </button>
            )}
          </li>
        )}
        {view?.tracks.map((track) => {
          const missing = track.absence_intervals?.length || 0;
          const name = trackName(track);
          const active = track.track_id === selected;
          const notes = [
            track.needs_categorization && "Chưa phân lớp",
            track.granularity === "detector_coarse" && "Lớp sơ bộ",
            track.review_state === "reviewed_accepted" && "Đã duyệt",
            missing > 0 && `Vắng ${missing} đoạn`,
            track.open_issues > 0 && `${track.open_issues} lỗi QC`,
          ]
            .filter(Boolean)
            .join(" · ");
          return (
            <li key={track.track_id}>
              <button
                type="button"
                title={[name, track.track_id, notes, "Nhấp đúp để xem cận cảnh"].filter(Boolean).join("\n")}
                aria-label={`${name}, F${track.first_frame} đến F${track.last_frame}, ${track.keyframe_count} mốc. ${notes}`}
                aria-pressed={active}
                className={active ? "track-item is-selected" : "track-item"}
                onClick={(event) => view.select(track, event.detail)}
                onKeyDown={(event) => {
                  if (event.key === " ") event.stopPropagation();
                }}
              >
                <span className="track-name">
                  <span
                    className="track-dot"
                    style={{ background: getClassColor(track.nuscenes_category || track.class_name) }}
                  />
                  <span>{name}</span>
                  {track.open_issues > 0 && <b className="track-issue">!{track.open_issues}</b>}
                  {track.needs_categorization && <b className="track-unset">?</b>}
                </span>
                <span className="track-frames">
                  F{track.first_frame}–F{track.last_frame}
                </span>
                <span className="track-anchors" data-empty={!track.keyframe_count}>
                  {track.keyframe_count || "–"}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function ClassList() {
  return (
    <section id="panel-classes" className="rail-panel" hidden>
      <small>Chọn lớp cho hộp mới · Số vật thể trong cảnh</small>
      <ClassButtons />
    </section>
  );
}

function Segments() {
  return (
    <section id="panel-segments" className="rail-panel" hidden>
      <div className="panel-controls batch-controls">
        <div className="section-label">Duyệt theo nhóm</div>
        <div className="field-grid-2">
          <label className="field-stack">
            <span>Lớp vật thể</span>
            <select id="batch-filter-class" className="select-compact">
              <option value="all">Tất cả lớp</option>
            </select>
          </label>
          <label className="field-stack">
            <span>Rủi ro tối đa</span>
            <input
              id="batch-filter-max-risk"
              type="number"
              min="0"
              max="1"
              step="0.05"
              defaultValue="0.40"
              className="input-compact tabular"
            />
          </label>
        </div>
        <div className="batch-btn-row">
          <button id="btn-batch-preview" type="button" className="btn btn-xs">
            Xem trước
          </button>
          <button id="btn-batch-apply" type="button" className="btn btn-xs btn-primary">
            Duyệt nhóm
          </button>
        </div>
        <BatchPreview />
      </div>
      <SegmentLists />
    </section>
  );
}

function QualityChecks() {
  return (
    <section id="panel-qa" className="rail-panel" hidden>
      <div className="panel-controls qa-toolbar">
        <button id="btn-run-qc-points" type="button" className="btn btn-xs">
          Kiểm tra điểm LiDAR
        </button>
        <button id="btn-new-issue" type="button" className="btn btn-xs btn-primary">
          + Báo lỗi
        </button>
      </div>
      <QualityLists />
    </section>
  );
}

function ClassButtons() {
  const choices = classChoices.useSnapshot();
  return (
    <div id="class-list">
      {choices?.options.map(({ value, label, count }) => (
        <button
          key={value}
          type="button"
          title={value}
          aria-pressed={choices.selected === value}
          onClick={() => choices.choose(value)}
        >
          <span className="track-dot" style={{ background: getClassColor(value) }} />
          {label}
          <small>{count}</small>
        </button>
      ))}
    </div>
  );
}
