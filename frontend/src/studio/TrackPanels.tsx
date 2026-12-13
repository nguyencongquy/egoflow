import { useLayoutEffect, useRef, useState } from "react";
import { CheckOutlined, SearchOutlined } from "@ant-design/icons";
import { SegmentLists } from "./ReviewLists";
import { QualityLists } from "./QualityLists";
import { classChoices, trackRows } from "./editorState";
import { getClassColor, trackName } from "./state.js";

export function TrackPanels() {
  return (
    <aside className="studio-left workspace-tracks" aria-label="Danh sách vật thể và kiểm tra"
      onKeyDown={(event) => {
        if (event.key === " ") event.stopPropagation();
      }}
    >
      <div className="rail-tabs rail-tabs-3" role="tablist" aria-label="Nội dung thanh bên"
        onKeyDown={(event) => {
          const tabs = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]'));
          const index = tabs.indexOf(event.target as HTMLButtonElement);
          const next = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: tabs.length - 1 }[event.key];
          if (next === undefined) return;
          event.preventDefault();
          event.stopPropagation();
          const tab = tabs[(next + tabs.length) % tabs.length];
          tab.focus();
          tab.click();
        }}
      >
        <button
          id="tab-tracks"
          aria-controls="panel-tracks"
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
          aria-controls="panel-classes"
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
          aria-controls="panel-segments"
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
          aria-controls="panel-qa"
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
    <section id="panel-tracks" role="tabpanel" aria-labelledby="tab-tracks" className="rail-panel" aria-label="Danh sách vật thể">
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
          const suffix = name.lastIndexOf(" ");
          const coarse = track.granularity === "detector_coarse";
          const accepted = track.review_state === "reviewed_accepted";
          const active = track.track_id === selected;
          const notes = [
            track.needs_categorization && "Chưa phân lớp",
            coarse && "Lớp sơ bộ",
            accepted && "Đã duyệt",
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
              >
                <span className="track-summary">
                  <span className="track-name">
                    <span
                      className="track-dot"
                      style={{ background: getClassColor(track.nuscenes_category || track.class_name) }}
                    />
                    <span className="track-label">
                      <span>{name.slice(0, suffix)}</span>
                      <span>{name.slice(suffix)}</span>
                    </span>
                    {track.open_issues > 0 && <b className="track-issue">!{track.open_issues}</b>}
                    {track.needs_categorization && <b className="track-unset">?</b>}
                  </span>
                  {(missing > 0 || coarse || accepted) && (
                    <span className="track-flags">
                      {missing > 0 && <span className="track-flag absent" title={`Vắng ${missing} đoạn`}>Vắng {missing}</span>}
                      {coarse && <span className="track-flag coarse" title="Lớp sơ bộ">Sơ bộ</span>}
                      {accepted && <span className="track-flag accepted">Đã duyệt</span>}
                    </span>
                  )}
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
  const choices = classChoices.useSnapshot();
  return (
    <section id="panel-classes" role="tabpanel" aria-labelledby="tab-classes" className="rail-panel" hidden>
      {choices && <ClassButtons key={choices.scene} choices={choices} />}
    </section>
  );
}

function Segments() {
  return (
    <section id="panel-segments" role="tabpanel" aria-labelledby="tab-segments" className="rail-panel" hidden>
      <SegmentLists />
    </section>
  );
}

function QualityChecks() {
  return (
    <section id="panel-qa" role="tabpanel" aria-labelledby="tab-qa" className="rail-panel" hidden>
      <QualityLists />
    </section>
  );
}

function ClassButtons({ choices }: { choices: NonNullable<ReturnType<typeof classChoices.useSnapshot>> }) {
  const [query, setQuery] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const term = query.trim().toLowerCase();
  const options = choices.options
    .filter(({ value, label }) => (label + " " + value).toLowerCase().includes(term))
    .sort((a, b) => b.count - a.count);
  return (
    <>
      <div className="class-heading">
        <label className="track-search">
          <SearchOutlined />
          <input
            ref={search}
            type="search"
            aria-label="Tìm lớp theo tên hoặc mã"
            placeholder="Tìm tên hoặc mã lớp"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <div><span>Lớp cho hộp mới</span><span>Vật thể trong cảnh</span></div>
      </div>
      <div id="class-list" key={term}>
        {!options.length && (
          <div className="track-empty">
            Không tìm thấy lớp
            <button type="button" className="btn btn-xs" onClick={() => { setQuery(""); search.current?.focus(); }}>
              Xóa tìm kiếm
            </button>
          </div>
        )}
        {options.map(({ value, label, count }) => (
          <button
            key={value}
            type="button"
            title={value}
            aria-pressed={choices.selected === value}
            onClick={() => { setQuery(""); choices.choose(value); }}
          >
            <span className="track-name">
              <span className="track-dot" style={{ background: getClassColor(value) }} />
              <span>{label}</span>
            </span>
            {choices.selected === value && <CheckOutlined />}
            <span className="class-count" data-empty={!count}>{count}</span>
          </button>
        ))}
      </div>
    </>
  );
}
