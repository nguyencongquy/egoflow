import { useLayoutEffect, useRef, useState } from "react";
import { CheckOutlined, SearchOutlined } from "@ant-design/icons";
import { SegmentLists } from "./ReviewLists";
import { QualityLists } from "./QualityLists";
import { classChoices, trackRows } from "./editorState";
import { getClassColor, trackName } from "./state.js";

export function TrackPanels() {
  return (
    <aside className="studio-left workspace-tracks" aria-label="Objects and review"
      onKeyDown={(event) => {
        if (event.key === " ") event.stopPropagation();
      }}
    >
      <div className="rail-tabs rail-tabs-3" role="tablist" aria-label="Sidebar content"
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
          Objects{" "}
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
          Classes
        </button>
        <button
          id="tab-segments"
          aria-controls="panel-segments"
          title="Unreviewed segments"
          type="button"
          className="rail-tab"
          role="tab"
          aria-selected="false"
          data-rail="segments"
        >
          Segments{" "}
          <span id="segments-count" className="tabular">
            0
          </span>
        </button>
        <button
          id="tab-qa"
          aria-controls="panel-qa"
          title="Automatic warnings and open issues"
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
    <section id="panel-tracks" role="tabpanel" aria-labelledby="tab-tracks" className="rail-panel" aria-label="Object list">
      <div className="track-search-bar">
        <label className="track-search">
          <SearchOutlined />
          <input
            id="track-filter-input"
            type="search"
            aria-label="Find an object by name or ID"
            placeholder="Search name or ID"
          />
        </label>
        <select id="class-filter-select" className="select-compact" aria-label="Filter by class">
          <option value="all">All classes</option>
        </select>
      </div>
      <div className="track-columns">
        <label title="Show only objects with a box in this frame">
          <input id="tracks-in-frame" type="checkbox" /> This frame only
        </label>
        <span>Frame</span>
        <span>Anchor</span>
      </div>
      <ul ref={list} id="track-list" className="track-list" aria-label="Scene objects">
        {view && !view.tracks.length && (
          <li className="track-empty">
            <span>{view.emptyMessage}</span>
            {view.filtered && (
              <button className="btn btn-xs" onClick={view.clearFilters}>
                Clear filters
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
            track.needs_categorization && "Unclassified",
            coarse && "Provisional class",
            accepted && "Approved",
            missing > 0 && `Absent ${missing} segments`,
            track.open_issues > 0 && `${track.open_issues} QC issues`,
          ]
            .filter(Boolean)
            .join(" · ");
          return (
            <li key={track.track_id}>
              <button
                type="button"
                title={[name, track.track_id, notes, "Double-click to focus"].filter(Boolean).join("\n")}
                aria-label={`${name}, F${track.first_frame} to F${track.last_frame}, ${track.keyframe_count} anchors. ${notes}`}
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
                      {missing > 0 && <span className="track-flag absent" title={`Absent ${missing} segments`}>Absent {missing}</span>}
                      {coarse && <span className="track-flag coarse" title="Provisional class">Provisional</span>}
                      {accepted && <span className="track-flag accepted">Approved</span>}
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
            aria-label="Find class by name or code"
            placeholder="Search class name or code"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <div><span>Class for new boxes</span><span>Scene objects</span></div>
      </div>
      <div id="class-list" key={term}>
        {!options.length && (
          <div className="track-empty">
            No classes found
            <button type="button" className="btn btn-xs" onClick={() => { setQuery(""); search.current?.focus(); }}>
              Clear search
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
